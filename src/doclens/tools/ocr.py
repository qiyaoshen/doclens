"""Local Tesseract adapter and deterministic candidates; no answers or model calls.

Coordinates remain in original-image pixels. OCR text is untrusted document data,
not instructions. Engine line/paragraph grouping is a proposal, not ground truth.
"""
import base64
import csv
from dataclasses import dataclass, asdict
import hashlib
from io import BytesIO, StringIO
import math
import shutil
import subprocess
import time

from PIL import Image
from doclens.types import PreparedInput
from doclens.tools.crop import Region

OCR_SETTINGS = {"language": "eng", "psm": 3, "timeout_seconds": 60}
FIELDS = ['level','page_num','block_num','par_num','line_num','word_num',
          'left','top','width','height','conf','text']


@dataclass(frozen=True)
class Candidate:
    """Selectable OCR group; bbox uses left/top inclusive, right/bottom exclusive."""
    candidate_id: str
    kind: str
    text: str
    pixel_box: tuple[int, int, int, int]
    word_ids: tuple[str, ...]


def _union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def parse_tsv(tsv: str, size: tuple[int, int]) -> tuple[list[dict], list[Candidate]]:
    """Validate one-page TSV and group all nonempty words, including low confidence.

    No confidence filtering: dropping weak digits would hide evidence failures.
    Stable IDs follow Tesseract hierarchy order; they do not assert reading order.
    """
    if len(size) != 2 or any(type(x) is not int or x <= 0 for x in size):
        raise ValueError('Invalid image dimensions.')
    reader = csv.DictReader(StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE)
    if reader.fieldnames != FIELDS:
        raise ValueError('Unexpected OCR TSV columns.')
    words, seen, page_seen = [], set(), False
    for row in reader:
        if None in row or any(row[k] is None for k in FIELDS):
            raise ValueError('Malformed OCR TSV row.')
        try:
            values = {k: int(row[k]) for k in FIELDS[:10]}
            conf = float(row['conf'])
        except ValueError:
            raise ValueError('Invalid OCR numeric field.') from None
        level = values['level']
        if not 1 <= level <= 5 or values['page_num'] != 1 or not math.isfinite(conf):
            raise ValueError('Expected finite, single-page OCR output.')
        if any(values[k] < 0 for k in FIELDS[2:10]):
            raise ValueError('Negative OCR coordinate or hierarchy.')
        left, top, width, height = (values[k] for k in ['left','top','width','height'])
        if left + width > size[0] or top + height > size[1]:
            raise ValueError('OCR box outside original image.')
        if level == 1:
            if page_seen or (left,top,width,height) != (0,0,*size):
                raise ValueError('OCR page dimensions differ from original image.')
            page_seen = True
        if level != 5 or not row['text'].strip():
            continue
        key = tuple(values[k] for k in ['block_num','par_num','line_num','word_num'])
        if min(key) <= 0 or key in seen or width <= 0 or height <= 0 or not 0 <= conf <= 100:
            raise ValueError('Invalid or duplicate OCR word.')
        seen.add(key)
        words.append({'key': key, 'text': row['text'].strip(), 'confidence': conf,
                      'pixel_box': (left,top,left+width,top+height)})
    if not page_seen:
        raise ValueError('OCR page header missing.')
    words.sort(key=lambda w:w['key'])
    for index, word in enumerate(words,1):
        word['word_id'] = f'word-{index:04d}'
    candidates = []
    for kind, depth in [('line',3),('paragraph',2)]:
        groups = {}
        for word in words:
            groups.setdefault(word['key'][:depth],[]).append(word)
        for index, group in enumerate(groups.values(),1):
            candidates.append(Candidate(f'{kind}-{index:04d}',kind,
                ' '.join(w['text'] for w in group), _union([w['pixel_box'] for w in group]),
                tuple(w['word_id'] for w in group)))
    return words, candidates


def region_for_candidates(candidates: list[Candidate], selected: list[str], size: tuple[int,int]) -> Region:
    """Union up to eight explicit known IDs; never guess an unknown ID or coordinate.

    Shared words across line/paragraph candidates are harmless; distant selections
    can create a large box, which later evaluation must report rather than hide.
    """
    if not isinstance(selected,list) or not 1 <= len(selected) <= 8 or any(not isinstance(x,str) for x in selected):
        raise ValueError('Select one to eight candidate IDs.')
    if len(set(selected)) != len(selected):
        raise ValueError('Duplicate candidate selection.')
    mapping = {c.candidate_id:c for c in candidates}
    if len(mapping) != len(candidates) or any(x not in mapping for x in selected):
        raise ValueError('Unknown or duplicate candidate ID.')
    if len(size)!=2 or any(type(x) is not int or x<=0 for x in size):
        raise ValueError('Invalid image dimensions.')
    boxes=[mapping[x].pixel_box for x in selected]
    for l,t,r,b in boxes:
        if not (0<=l<r<=size[0] and 0<=t<b<=size[1]):
            raise ValueError('Candidate box outside original image.')
    l,t,r,b=_union(boxes)
    return Region(l/size[0],t/size[1],r/size[0],b/size[1])


def extract_text(prepared: PreparedInput) -> dict:
    """Run local OCR on frozen image bytes; never reopen the input path or load .env.

    No shell, upload, automatic retry or orientation/size transformation. Failures
    are sanitized; raw backend stderr may contain document text and is not exposed.
    """
    executable=shutil.which('tesseract')
    if executable is None:
        raise RuntimeError('Tesseract is not installed or is not on PATH.')
    raw=base64.b64decode(prepared.image_url.split(',',1)[1],validate=True)
    with Image.open(BytesIO(raw)) as im:
        if im.size != prepared.size or im.getexif().get(274,1)!=1:
            raise ValueError('OCR requires matching dimensions and unrotated source bytes.')
    start=time.perf_counter()
    try:
        version=subprocess.run([executable,'--version'],capture_output=True,timeout=10,check=True).stdout.decode().splitlines()[0]
        output=subprocess.run([executable,'stdin','stdout','-l',OCR_SETTINGS['language'],
            '--psm',str(OCR_SETTINGS['psm']),'tsv'],input=raw,capture_output=True,
            timeout=OCR_SETTINGS['timeout_seconds'],check=True)
        tsv=output.stdout.decode('utf-8')
    except subprocess.TimeoutExpired:
        raise RuntimeError('Local OCR timed out; no retry.') from None
    except (OSError,subprocess.CalledProcessError,UnicodeError,IndexError):
        raise RuntimeError('Local OCR failed; check engine and English language data.') from None
    words,candidates=parse_tsv(tsv,prepared.size)
    return {'schema_version':'ocr-candidates-v1','backend':'tesseract','backend_version':version,
            'settings':dict(OCR_SETTINGS),'image_sha256':hashlib.sha256(raw).hexdigest(),
            'source_size':list(prepared.size),'elapsed_seconds':round(time.perf_counter()-start,6),
            'status':'completed' if words else 'no_text','words':words,
            'candidates':[asdict(c) for c in candidates], 'raw_tsv':tsv}
