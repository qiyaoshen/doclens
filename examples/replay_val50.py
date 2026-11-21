"""Build a standalone HTML replay from the completed VAL50 experiment (offline)."""
import argparse
from html import escape
from pathlib import Path

from doclens.adaptive_policy import recorded_decision
from doclens.data.manifest import prepare_sample
from doclens.inspection import load_state as load_inspection
from doclens.runner import load_state as load_baseline
from doclens.tools.crop import Region, crop_region

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_IDS = ('41686', '62139', '57248')
STRATEGIES = {'A': '整页回答', 'B': '固定重读', 'C': '自适应重读'}


def render_case(item, states, image_root):
    """Use the saved final answers, including any historical failure or fallback."""
    sid = item['sample_id']
    page = prepare_sample(item, image_root)
    cards = []
    overlays = []
    for label, state in states.items():
        record = state['records'][sid]
        answer = escape(record['answer'] or '（无回答）')
        calls = record.get('calls', [])
        count = int(record['call_reserved']) if label == 'A' else len(calls)
        details = ''
        if calls and calls[0]['response']:
            details += '<p>初答<br>' + escape(calls[0]['response']['answer'] or '（空）') + '</p>'
        if label == 'C':
            decision = recorded_decision(record)
            action = {'crop': '裁剪重读', 'finish': '结束'}.get(getattr(decision, 'action', None), '无有效决策')
            details += f'<p>决策 · {action}</p>'
        for tool in record.get('tools', []):
            if tool['status'] != 'completed':
                continue
            crop, trace = crop_region(page, Region(*tool['bbox']))
            if any(trace[key] != tool[key] for key in ('pixel_box', 'image_sha256')):
                raise ValueError(f'{label} / {sid}: crop differs from saved trace')
            # Use the actual padded pixel box fed to the rereader.
            left, top, right, bottom = trace['pixel_box']
            width, height = page.size
            style = (f'left:{100*left/width:.4f}%;top:{100*top/height:.4f}%;'
                     f'width:{100*(right-left)/width:.4f}%;height:{100*(bottom-top)/height:.4f}%')
            overlays.append(f'<span class="region region-{label}" style="{style}"><b>{label}</b></span>')
            details += f'<figure><a href="{crop.image_url}" download="{sid}-{label}.png"><img src="{crop.image_url}" alt="{label} 实际裁剪区域"></a><figcaption>重读时提供的局部图</figcaption></figure>'
        cards.append(f'<article><h3>{label} · {STRATEGIES[label]}</h3><small>{count} 次调用 · {escape(record["status"])}</small>{details}<p><strong>最终回答</strong><br>{answer}</p></article>')
    return f'<section id="q{sid}"><small>DocVQA · {sid}</small><h2>{escape(page.question)}</h2><details><summary>展开原图与裁剪位置</summary><div class="sheet"><img src="{page.image_url}" alt="文档原图">{"".join(overlays)}</div></details><div class="cards">{"".join(cards)}</div></section>'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ids', nargs='+', default=DEFAULT_IDS, help='Question IDs from the VAL50 manifest')
    parser.add_argument('--output', type=Path, default=ROOT/'runs/demo/val50.html')
    args = parser.parse_args()
    prefix = ROOT/'runs'/'docvqa-val50-5017'
    states = {k: loader(prefix.with_name(prefix.name + suffix)) for k, loader, suffix in (
        ('A', load_baseline, '-a-rerun1'), ('B', load_inspection, '-b'), ('C', load_inspection, '-c'))}
    manifest = states['A']['manifest']
    if any(state['manifest'] != manifest for state in states.values()):
        parser.error('Run manifests differ')
    items = {row['sample_id']: row for row in manifest['samples']}
    ids = list(dict.fromkeys(args.ids))
    if any(sid not in items for sid in ids):
        parser.error('Select IDs from the VAL50 manifest')
    if args.output.suffix.lower() != '.html':
        parser.error('Output must be an HTML file')
    cases = ''.join(render_case(items[sid], states, ROOT/'data/docvqa') for sid in ids)
    links = ' · '.join(f'<a href="#q{sid}">{sid}</a>' for sid in ids)
    html = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DocLens · VAL50 回放</title><style>
    *{box-sizing:border-box}body{font:16px/1.55 system-ui,sans-serif;margin:auto;max-width:1160px;padding:24px;color:#172e40;background:#f4f7f8}section{margin:32px 0}h2{font-size:1.3rem}a{color:#125876}article,details{background:white;padding:16px;border:1px solid #cbd6da;border-radius:8px}details{margin-bottom:12px}summary{cursor:pointer}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:12px}img{max-width:100%;height:auto}figure{margin:12px 0}small,figcaption{color:#475865}article{overflow-wrap:anywhere}h3{margin:0}
    .sheet{position:relative;width:fit-content;max-width:100%}.sheet img{display:block}.region{position:absolute;border:2px solid #0058a5;pointer-events:none}.region b{position:absolute;bottom:100%;background:#0058a5;color:white;padding:0 3px;font-size:12px}.region-C{border:2px dashed #aa3913}.region-C b{bottom:auto;top:100%;right:0;background:#aa3913}
    </style><main><h1>DocLens · 文档问答回放</h1><p>来自 VAL50 实验的独立回答。展开原图可核对答案和裁剪位置。</p>'''
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html + '<nav>题号 · ' + links + '</nav>' + cases + '</main></html>', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
