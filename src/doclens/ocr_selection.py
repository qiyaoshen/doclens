"""Frozen OCR inputs and strict selection contract; no answer references or API calls."""
from dataclasses import asdict
import json
import math
from pathlib import Path
from doclens.storage import content_hash
from doclens.tools.ocr import Candidate, parse_tsv, region_for_candidates
from doclens.tools.crop import _parse_object

SELECTION_SETTINGS={'max_candidates':300,'max_payload_chars':60000,'max_selected':8}


def load_ocr_bundle(directory: Path, manifest: dict) -> dict:
    """Verify all precomputed OCR before billing; reconstruct candidates from raw TSV.

    Accept the original I05.1 summary without status only when all manifest rows
    are present. Never trust summary paths or externally edited candidate boxes.
    """
    summary=json.loads((directory/'summary.json').read_text())
    ids=[x['sample_id'] for x in manifest['samples']]
    if (summary.get('manifest_hash')!=content_hash(manifest)
        or summary.get('status','completed')!='completed'
        or [r['sample_id'] for r in summary.get('samples',[])]!=ids):
        raise ValueError('OCR preparation must match the complete manifest and order.')
    bundle={}
    for item in manifest['samples']:
        path=directory/(content_hash(item)+'.json')
        data=json.loads(path.read_text())
        if (data.get('schema_version')!='ocr-candidates-v1' or data.get('sample_id')!=item['sample_id']
            or data.get('input_hash')!=item['input_hash'] or data.get('image_sha256')!=item['image_sha256']
            or data.get('source_size')!=item['size']):
            raise ValueError('OCR artifact does not match frozen image input.')
        words,candidates=parse_tsv(data['raw_tsv'],tuple(item['size']))
        canonical=json.loads(json.dumps([asdict(c) for c in candidates]))
        if canonical!=data['candidates'] or json.loads(json.dumps(words))!=data['words']:
            raise ValueError('OCR candidates differ from raw TSV.')
        if data.get('status')!=('completed' if words else 'no_text'):
            raise ValueError('OCR status disagrees with extracted words.')
        elapsed=data.get('elapsed_seconds')
        if type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed<0:
            raise ValueError('Invalid OCR preparation duration.')
        bundle[item['sample_id']]={'source_size':item['size'],'candidates':canonical,
            'artifact_hash':content_hash(data),'preparation_seconds':elapsed,
            'backend_version':data['backend_version'],'settings':data['settings']}
    return bundle


def selection_payload(question: str, entry: dict) -> str:
    """Bound the full input; never silently drop/truncate candidates or their text."""
    candidates=entry['candidates']
    if not candidates:
        raise ValueError('ocr_no_candidates')
    if len(candidates)>SELECTION_SETTINGS['max_candidates']:
        raise ValueError('ocr_candidate_limit')
    payload=json.dumps({'question':question,'source_size':entry['source_size'],
        'candidates':[{k:c[k] for k in ['candidate_id','kind','text','pixel_box']} for c in candidates]},
        ensure_ascii=False,separators=(',',':'))
    if len(payload)>SELECTION_SETTINGS['max_payload_chars']:
        raise ValueError('ocr_payload_limit')
    return payload


def parse_selection(text: str, entry: dict):
    """Return (IDs, Region); empty IDs explicitly decline, never invent a bbox."""
    data=_parse_object(text)
    if set(data)!={'selected_ids'} or not isinstance(data['selected_ids'],list):
        raise ValueError('Selection must contain only selected_ids as a list.')
    ids=data['selected_ids']
    if not ids:
        return [],None
    candidates=[Candidate(**c) for c in entry['candidates']]
    return ids,region_for_candidates(candidates,ids,tuple(entry['source_size']))
