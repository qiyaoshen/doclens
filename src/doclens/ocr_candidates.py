"""Offline manifest-to-OCR candidate CLI; --execute runs local OCR, not a model."""
import argparse
from pathlib import Path

from doclens.data.manifest import load_manifest, preflight, prepare_sample
from doclens.storage import run_lock, write_atomic, content_hash
from doclens.tools.ocr import extract_text
from doclens.runner import code_hash


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--image-root',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--execute',action='store_true',help='Run local OCR only; no API calls.')
    args=parser.parse_args(argv)
    manifest=load_manifest(args.manifest);preflight(manifest,args.image_root)
    if not args.execute:
        print(f'Preflight OK: {len(manifest["samples"])} samples; OCR executions=0; API calls=0.')
        return
    args.output_dir.mkdir(parents=True,exist_ok=True)
    with run_lock(args.output_dir):
        if any(x.name!='.lock' for x in args.output_dir.iterdir()):
            raise ValueError('Output directory is not empty; use a new directory. No overwrite or resume.')
        summary={'schema_version':'ocr-preparation-v1','manifest_hash':content_hash(manifest),'api_calls':0,'expected_samples':len(manifest['samples']),
                 'status':'in_progress','code_hash':code_hash(),'samples':[]}
        write_atomic(args.output_dir/'summary.json',summary)
        for item in manifest['samples']:
            # Filenames use hashes, not external sample IDs as filesystem paths.
            filename=content_hash(item)+'.json'
            try:
                result=extract_text(prepare_sample(item,args.image_root))
            except (RuntimeError,ValueError,OSError):
                summary.update(status='failed',failed_sample_id=item['sample_id'])
                write_atomic(args.output_dir/'summary.json',summary)
                raise
            result.update(sample_id=item['sample_id'],input_hash=item['input_hash'])
            write_atomic(args.output_dir/filename,result)
            summary['samples'].append({'sample_id':item['sample_id'],'file':filename,'status':result['status'],
                'word_count':len(result['words']),'candidate_count':len(result['candidates']),
                'elapsed_seconds':result['elapsed_seconds']})
            write_atomic(args.output_dir/'summary.json',summary)
        summary['status']='completed'
        write_atomic(args.output_dir/'summary.json',summary)
        print(f'Local OCR complete: {len(summary["samples"])} samples; API calls=0. Outputs: {args.output_dir}')


if __name__=='__main__':
    main()
