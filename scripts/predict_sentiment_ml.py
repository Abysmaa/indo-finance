"""Optional offline inference for a reviewed local, fine-tuned sentiment classifier."""
import argparse
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset',type=Path,required=True);p.add_argument('--model-dir',type=Path,required=True)
    p.add_argument('--model-reference',required=True);p.add_argument('--revision',required=True)
    p.add_argument('--license-reference',required=True);p.add_argument('--license-reviewed',action='store_true',required=True)
    p.add_argument('--label-map',required=True,help='JSON classifier label -> Positif/Netral/Negatif')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not args.model_dir.is_dir():p.error('Use reviewed local weights; this script never downloads models')
    import pandas as pd
    import torch
    import transformers
    from transformers import AutoTokenizer,AutoModelForSequenceClassification,pipeline,set_seed
    set_seed(42)
    mapping=json.loads(args.label_map)
    tokenizer=AutoTokenizer.from_pretrained(args.model_dir,local_files_only=True,trust_remote_code=False)
    model,loading=AutoModelForSequenceClassification.from_pretrained(args.model_dir,local_files_only=True,trust_remote_code=False,output_loading_info=True)
    if loading.get('missing_keys') or loading.get('mismatched_keys'):
        p.error('Checkpoint has uninitialized/mismatched weights; a trained classifier head is required')
    classifier=pipeline('text-classification',model=model,tokenizer=tokenizer,device=-1)
    frame=pd.read_csv(args.dataset)
    predicted=classifier(frame.text.tolist(),truncation=True,max_length=256,batch_size=8)
    labels=[mapping[result['label']] for result in predicted]
    if not set(labels).issubset({'Positif','Netral','Negatif'}):p.error('Invalid label mapping')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    pd.DataFrame({'id':frame.id,'prediction':labels}).to_csv(args.output,index=False)
    args.output.with_suffix('.manifest.json').write_text(json.dumps({'model':args.model_reference,
        'revision':args.revision,'license':args.license_reference,'seed':42,'device':'CPU',
        'torch':torch.__version__,'transformers':transformers.__version__,
        'tokenizer':type(tokenizer).__name__,'label_mapping':mapping,
        'max_length':256,'batch_size':8,'trained_classifier_required':True},indent=2),encoding='utf-8')


if __name__=='__main__':main()
