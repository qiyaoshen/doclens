"""Run the local single-image QA form with the project's existing Python environment."""
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs

from doclens.config import load_config
from doclens.models.client import ModelRequestError
from doclens.service import answer_question, prepare_input
from doclens.types import QAInput

PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>DocLens 单页问答</title>
<style>body{max-width:40rem;margin:3rem auto;padding:1rem;font:17px/1.6 system-ui;color:#243746}
label,textarea,button{display:block;margin:.7rem 0}textarea{width:95%}output{white-space:pre-wrap}</style>
<h1>DocLens 单页问答</h1><form><label>文档图片 <input id="picture" type="file" accept="image/png,image/jpeg,image/webp" required></label>
<label>问题<textarea id="question" rows="2" maxlength="2000" required></textarea></label>
<button>发送给 DeepSeek（一次调用）</button></form><output aria-live="polite"></output>
<script>
const form=document.querySelector('form'), button=form.querySelector('button'), output=document.querySelector('output');
form.onsubmit=async event=>{
 event.preventDefault(); if(button.disabled)return;
 const image=document.querySelector('#picture').files[0], q=document.querySelector('#question').value.trim();
 if(!q || image.size>20*1024*1024){output.textContent='请填写问题并选择不超过 20 MiB 的图片。';return}
 button.disabled=true;output.textContent='正在读取文档…';
 try{const res=await fetch('/ask?'+new URLSearchParams({q}),{method:'POST',headers:{'X-DocLens-Token':'TOKEN'},body:image});
 output.textContent=(await res.json()).message;}catch{output.textContent='未收到完整响应，请检查本地服务。'}
 finally{button.disabled=false}
};</script></html>"""


class Handler(BaseHTTPRequestHandler):
    """Serve one local form. Only that form can submit a billed request."""
    def log_message(self, *args):
        pass  # The request path can contain the user's question.

    def send_body(self, status, body, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != self.server.authority:
            return self.send_error(404)
        self.send_body(200, PAGE.replace("TOKEN", self.server.token).encode(), "text/html")

    def do_POST(self):
        path, _, query = self.path.partition("?")
        if (path != "/ask" or self.headers.get("Host") != self.server.authority
                or self.headers.get("X-DocLens-Token") != self.server.token):
            return self.send_error(403)
        try:
            question = parse_qs(query).get("q", [""])[0].strip()
            length = int(self.headers.get("Content-Length", "0"))
            if not question or len(question) > 2000 or not 0 < length <= 20 * 1024**2:
                raise ValueError("请检查问题长度及图片大小。")
            with NamedTemporaryFile() as upload:
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError("图片上传不完整。")
                upload.write(data)
                upload.flush()
                prepared = prepare_input(QAInput(Path(upload.name), question))
            result = answer_question(prepared, load_config())
            status, message = 200, result.answer or "模型未返回答案。"
            if result.finish_reason != "stop":
                message += "\n响应可能不完整。"
        except ModelRequestError as exc:
            status, message = 502, str(exc)
        except (ValueError, OSError):
            status, message = 400, "请检查图片格式、尺寸、问题和本地 API 配置。"
        self.send_body(status, json.dumps({"message": message}, ensure_ascii=False).encode(), "application/json")


def main():
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.authority = f"127.0.0.1:{server.server_port}"
        server.token = secrets.token_urlsafe(32)
        print(f"DocLens: http://{server.authority}/  (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
