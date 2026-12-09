"""
title: 학교 문서 (작은 로컬 모델용)
description: hwpx-school 서식(계획서·결과보고서·가정통신문·회의록·기안문·학교폭력 서류·학습지·수행평가)을 작은 로컬 모델이 두 번의 호출(작성 안내 → 문서 만들기)로 만들게 한다. 원고는 마크다운, 서식은 hwpx-school 엔진이 입힌다.
author: hwpx-school
version: 0.3.0
license: Apache-2.0
"""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil

from fastapi import Request, UploadFile
from pydantic import BaseModel, Field
from open_webui.models.files import Files
from open_webui.models.users import Users
from open_webui.routers.files import upload_file_handler
from open_webui.storage.provider import Storage


async def _proc(argv, payload=None, timeout=300, env=None):
    p = await asyncio.create_subprocess_exec(*map(str, argv), stdin=asyncio.subprocess.PIPE,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                                             env=env)
    try:
        out, err = await asyncio.wait_for(
            p.communicate(json.dumps(payload, ensure_ascii=False).encode() if payload is not None else b''), timeout)
    except BaseException:
        p.kill()
        await p.wait()
        raise
    text = out.decode(errors='replace').strip()
    try:
        return json.loads(text[text.index('{'):])
    except ValueError:
        return {'ok': False, 'message': '작업기 오류', 'technical': (text + err.decode(errors='replace'))[-1500:]}


class Tools:
    class Valves(BaseModel):
        school_root: str = Field('~/hwpx-school', description='hwpx-school 저장소 자리(mcp·form 엔진을 uv sync 해 둔 곳)')
        school_home: str = Field('', description='선생님 자료 자리(학교양식·학교 정보.json). 비우면 ~/hwpx-school')
        docs_root: str = Field('', description='선생님별 작업 폴더의 뿌리. 비우면 <school_home>/만든문서/로컬모델')
        llm_url: str = Field('', description='외국어 섞임을 고칠 OpenAI 호환 주소(예: http://127.0.0.1:8090/v1). 비우면 찾기만 한다')
        llm_model: str = Field('', description='그 모델 이름. 비우면 /models 의 첫 모델')

    def __init__(self):
        self.file_handler = True
        self.valves = self.Valves()

    # ---------- 공통 ----------
    def _root(self) -> Path:
        return Path(self.valves.school_root).expanduser()

    def _env(self):
        env = dict(os.environ)
        for key, val in (('HWPX_SCHOOL_HOME', self.valves.school_home), ('HWPX_LOCAL_DOCS', self.valves.docs_root),
                         ('HWPX_LOCAL_LLM_URL', self.valves.llm_url), ('HWPX_LOCAL_LLM_MODEL', self.valves.llm_model)):
            if val:
                env[key] = os.path.expanduser(val)
        return env

    def _docs_root(self) -> Path:
        if self.valves.docs_root:
            return Path(self.valves.docs_root).expanduser()
        home = Path(self.valves.school_home or '~/hwpx-school').expanduser()
        return home / '만든문서' / '로컬모델'

    async def _worker(self, payload, timeout):
        r = self._root()
        return await _proc([r / 'mcp/.venv/bin/python', r / 'openwebui/worker.py'], payload, timeout, self._env())

    async def _side(self, payload, timeout):
        r = self._root()
        return await _proc([r / 'form/.venv/bin/python', r / 'openwebui/hwpx_side.py'], payload, timeout, self._env())

    def _user(self, user):
        if not user or user.get('role') not in ('admin', 'user'):
            raise PermissionError('로그인한 사용자만 쓸 수 있습니다.')
        uid = user['id']
        if not uid or Path(uid).name != uid:
            raise ValueError('Invalid user id')
        root = (self._docs_root() / uid).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return uid, root

    async def _upload(self, path: Path, user_id: str, request):
        user = await Users.get_user_by_id(user_id)
        with path.open('rb') as stream:
            up = UploadFile(file=stream, filename=path.name)
            res = await upload_file_handler(request=request, file=up, metadata={'source': 'school-local'},
                                            process=False, process_in_background=False, user=user)
        data = res.model_dump() if hasattr(res, 'model_dump') else res
        return data['id']

    async def _preview(self, hwpx: Path, user_id: str, request):
        out = hwpx.parent / '.school' / ('preview_' + hwpx.stem)
        if out.exists():
            shutil.rmtree(out, ignore_errors=True)
        r = await self._side({'action': 'preview', 'path': str(hwpx), 'out_dir': str(out), 'pages': 2}, 120)
        if not r.get('ok'):
            return None
        from PIL import Image
        ims = [Image.open(p).convert('RGB') for p in r['pngs'][:2]]
        h = max(im.height for im in ims)
        sheet = Image.new('RGB', (sum(im.width for im in ims) + 20 * (len(ims) - 1), h), 'white')
        x = 0
        for im in ims:
            sheet.paste(im, (x, 0))
            x += im.width + 20
        sheet.thumbnail((1400, 1000))
        png = out / f'{hwpx.stem}_미리보기.png'
        sheet.save(png)
        fid = await self._upload(png, user_id, request)
        return f'![미리보기](/api/v1/files/{fid}/content)'

    # ---------- 도구 ----------
    async def doc_guide(self, doc_type: str = '', __user__: dict = None) -> dict:
        """새 학교 문서를 만들기 전에 꼭 먼저 부른다. 그 문서 종류의 원고 쓰는 법(마크다운 꼴, 칸 이름, 글쓰기 규칙, 예시)을 돌려준다.
        doc_type: 계획서, 결과보고서, 가정통신문(알리기만), 가정통신문_회신서(통신문+회신서가 한 파일 — 동의·신청을 받을 때 이것 하나만), 회의록, 기안문, 학교폭력_사안접수보고서, 학교폭력_전담기구심의결과보고서,
        학교폭력_자체해결결과보고서, 학교폭력_자체해결동의서, 학교폭력_종결동의서, 학습지, 수행평가_문제지 중 하나. 비우면 만들 수 있는 종류와 못 만드는 종류를 알려 준다."""
        self._user(__user__)
        return await self._worker({'action': 'guide', 'doc_type': doc_type}, 30)

    async def make_doc(self, doc_type: str, filename: str, markdown: str, __user__: dict = None,
                       __request__: Request = None, __event_emitter__=None) -> dict:
        """doc_guide 에서 받은 꼴대로 쓴 마크다운 원고로 hwpx-school 서식 문서를 한 번에 만든다(외국어 섞임 자동 교정, 서식 입히기, 검사, 미리보기).
        doc_type: doc_guide 와 같은 종류 이름. filename: 저장할 파일 이름(확장자 없이, 예: 2027_교육정보부_운영계획). markdown: 원고 전체.
        결과의 download 링크와 preview 그림을 그대로 보여 주고, message·check·notes 의 빈칸·확인할 곳을 선생님께 짧게 알린다.
        기안문은 파일 대신 제목·본문 코드 블록(message)을 그대로 보여 준다."""
        uid, root = self._user(__user__)

        async def status(msg, done=False):
            if __event_emitter__:
                await __event_emitter__({'type': 'status', 'data': {'description': msg, 'done': done}})

        await status('원고를 서식에 맞춰 문서로 만드는 중…')
        r = await self._worker({'action': 'make', 'user_id': uid, 'doc_type': doc_type, 'filename': filename,
                                'markdown': markdown}, 600)
        if not r.get('ok'):
            await status('문서를 만들지 못했습니다.', True)
            r['next'] = '오류 내용을 보고 원고를 고쳐 make_doc 을 한 번 더 부르거나, 고칠 수 없으면 선생님께 그대로 알린다.'
            return r
        out = {'ok': True, 'doc_type': r['doc_type'], 'status': r['status'], 'message': r['message'],
               'check': r.get('check'), 'notes': r.get('notes'), 'summary': r.get('summary')}
        files = [Path(f) for f in r.get('files') or []]
        if files:
            await status('미리보기를 만드는 중…')
            links = []
            for f in files:
                fid = await self._upload(f, uid, __request__)
                links.append(f'[{f.name}](/api/v1/files/{fid}/content)')
            out['download'] = ' · '.join(links)
            try:
                out['preview'] = await self._preview(files[0], uid, __request__)
            except Exception as e:  # noqa: BLE001 — 미리보기 실패는 문서 실패가 아니다
                out['preview'] = None
                out['preview_error'] = f'{type(e).__name__}: {e}'
            out['note'] = ('미리보기는 근사 그림이라 줄바꿈·쪽나눔이 한/글과 다를 수 있다. 내기 전에 한/글에서 꼭 확인. '
                           'download 와 preview 는 고치지 말고 그대로 보여 준다.')
        await status(f"완성 ({r.get('seconds')}초)", True)
        return out

    async def my_files(self, __user__: dict = None, __files__: list = None) -> dict:
        """채팅에 올린 한/글 파일(.hwp/.hwpx)을 작업 폴더로 가져오고 목록을 보여 준다. 파일을 다루기 전에 먼저 부른다. 돌려준 path 를 read_doc 에 쓴다."""
        uid, root = self._user(__user__)
        got = []
        for a in __files__ or []:
            fid = a.get('id') or (a.get('file') or {}).get('id')
            if not fid:
                continue
            rec = await Files.get_file_by_id(fid)
            if not rec or rec.user_id != uid or Path(rec.filename).suffix.lower() not in ('.hwp', '.hwpx'):
                continue
            name = re.sub(r'[^\w.() -]', '_', Path(rec.filename).name)
            src = await asyncio.to_thread(Storage.get_file, rec.path)
            dest, n = root / name, 2
            # 같은 이름의 다른 파일이 있으면 _2, _3 … (같은 파일이면 그대로 쓴다)
            while dest.exists() and dest.read_bytes() != Path(src).read_bytes():
                dest = root / f'{Path(name).stem}_{n}{Path(name).suffix}'
                n += 1
            if not dest.exists():
                await asyncio.to_thread(shutil.copy2, src, dest)
            got.append({'name': rec.filename, 'path': str(dest)})
        files = sorted((p for p in root.iterdir() if p.is_file() and p.suffix.lower() in ('.hwp', '.hwpx')),
                       key=lambda p: -p.stat().st_mtime)[:20]
        return {'attached': got, 'recent_files': [{'name': p.name, 'path': str(p)} for p in files]}

    async def _file_op(self, payload, user, request, emitter, label):
        uid, root = self._user(user)
        if emitter:
            await emitter({'type': 'status', 'data': {'description': label + ' 중…', 'done': False}})
        r = await self._worker({'action': 'file', 'user_id': uid, **payload}, 600)
        links, paths = [], []
        for f in r.pop('files', None) or []:
            p = Path(f)
            if p.exists() and p.resolve().is_relative_to(root):
                fid = await self._upload(p, uid, request)
                links.append(f'[{p.name}](/api/v1/files/{fid}/content)')
                paths.append(str(p))
        if paths:
            r['paths'] = paths  # 이어서 read_doc 등에 쓸 경로
        if links:
            r['download'] = ' · '.join(links)
            r['note'] = 'download 링크를 고치지 말고 그대로 보여 준다.'
        if emitter:
            await emitter({'type': 'status', 'data': {'description': label + (' 완료' if r.get('ok') else ' 실패'), 'done': True}})
        return r

    async def compare_docs(self, path: str, path_b: str, __user__: dict = None, __request__: Request = None,
                           __event_emitter__=None) -> dict:
        """두 한/글 문서(예: 계획서와 결과보고서)의 날짜·숫자·금액·인원이 서로 맞는지 대조한다. 파일은 고치지 않는다."""
        return await self._file_op({'op': 'compare', 'path': path, 'path_b': path_b}, __user__, __request__,
                                   __event_emitter__, '두 문서 대조')

    async def renew_doc(self, path: str, year: int = 0, days_off: str = '', __user__: dict = None,
                        __request__: Request = None, __event_emitter__=None) -> dict:
        """작년 한/글 문서를 올해 것으로 바꾼 새 파일(제출본)과 바뀐 곳에 형광펜을 칠한 확인본을 만든다.
        학년도·날짜(같은 주·같은 요일)·요일·예산 합계를 맞춘다. 원본은 그대로 둔다.
        year: 새 학년도(0이면 문서 학년도+1). days_off: 재량휴업일 등 '2027-05-04 재량휴업일' 꼴(없으면 빈 값).
        결과의 questions(바뀐 담당자·올해 예산 등)는 선생님께 물어본다 — 답을 지어내지 않는다."""
        return await self._file_op({'op': 'renew', 'path': path, 'year': year or None, 'days_off': days_off},
                                   __user__, __request__, __event_emitter__, '작년 문서를 올해로 바꾸기')

    async def hide_names(self, path: str, __user__: dict = None, __request__: Request = None, __event_emitter__=None) -> dict:
        """학생 정보가 든 한/글 문서의 이름·주민번호·전화·전자우편·주소를 가명(학생A·전화1 등)으로 바꾼 새 파일을 만든다.
        학생 실명이 든 문서를 읽거나 고치기 전에 먼저 부르고, 그 뒤로는 가명 파일만 쓴다. 실명 대응표는 보이지 않는다."""
        return await self._file_op({'op': 'hide', 'path': path}, __user__, __request__, __event_emitter__, '가명으로 바꾸기')

    async def restore_names(self, path: str, __user__: dict = None, __request__: Request = None, __event_emitter__=None) -> dict:
        """가명(학생A 등)으로 쓴 한/글 문서를 대응표로 실명으로 되돌린 새 파일을 만든다."""
        return await self._file_op({'op': 'restore', 'path': path}, __user__, __request__, __event_emitter__, '실명으로 되돌리기')

    async def read_doc(self, path: str, teacher_confirmed: bool = False, __user__: dict = None) -> dict:
        """my_files·hide_names 가 돌려준 path 의 한/글 문서 글과 표를 읽는다(앞에서부터 최대 12,000자).
        teacher_confirmed: 가명 파일에 실명이 남았다는 경고가 있었고 선생님이 '그대로 읽어도 된다'고 답했을 때만 true."""
        uid, root = self._user(__user__)
        p = Path(path)
        p = (p if p.is_absolute() else root / p).resolve()
        if not p.is_relative_to(root):
            raise ValueError('내 작업 폴더의 파일만 읽을 수 있습니다.')
        marker = Path(str(p) + '.남음')
        if marker.exists() and not teacher_confirmed:
            return {'ok': False, 'blocked': True,
                    'message': '이 가명 파일에는 실명이 남았을 수 있어 읽지 않았습니다.',
                    'remaining': json.loads(marker.read_text()),
                    'next': '남은 곳을 선생님께 알리고 묻는다: 한/글에서 고쳐 다시 올리실지, 그대로 읽어도 될지. '
                            '선생님이 그대로 읽어도 된다고 답한 뒤에만 teacher_confirmed=true 로 다시 부른다.'}
        if p.suffix.lower() not in ('.hwp', '.hwpx') or not p.exists():
            raise ValueError('my_files 가 돌려준 한/글 파일 path 를 쓰세요.')
        return await self._side({'action': 'read', 'path': str(p), 'offset': 0, 'limit': 12000}, 120)
