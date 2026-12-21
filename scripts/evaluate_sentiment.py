"""Evaluate frozen baselines on permissioned HUMAN labels; never invent a dataset."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
from src.sentiment import analyze_sentiment, analyze_legacy, MODEL_VERSION

LABELS=('Positif','Netral','Negatif')
REQUIRED={'id','text','instrument','label','group_id','published_at','annotator','adjudicator','status','permission','source_url'}


def grouped_split(frame):
    if not REQUIRED.issubset(frame.columns): raise ValueError('Missing annotation/provenance columns')
    frame=frame.copy()
    if frame.empty: raise ValueError('Human-labeled dataset is empty; evaluation blocked')
    for column in REQUIRED:
        if frame[column].isna().any() or frame[column].astype(str).str.strip().eq('').any():
            raise ValueError(f'Missing human annotation metadata: {column}')
    if frame.id.duplicated().any(): raise ValueError('Duplicate IDs')
    if not frame.label.isin(LABELS).all(): raise ValueError('Invalid label')
    if not frame.status.isin(['adjudicated','excluded_ambiguous']).all(): raise ValueError('Invalid adjudication status')
    ambiguous=frame.status.eq('excluded_ambiguous').sum()
    frame=frame[frame.status.eq('adjudicated')].copy()
    if frame.empty: raise ValueError('No adjudicated human examples')
    # Conservative near-duplicate clustering: same normalized five-word prefix
    # or normalized full text must belong to the same supplied story group.
    frame['normalized']=frame.text.str.lower().map(lambda t:' '.join(re.findall(r'\w+',t)))
    for key in (frame.normalized,frame.normalized.map(lambda t:' '.join(t.split()[:5]))):
        if frame.groupby(key).group_id.nunique().gt(1).any():
            raise ValueError('Near-duplicate stories appear in different groups; adjudicate grouping')
    frame['published_at']=pd.to_datetime(frame.published_at,utc=True,errors='coerce')
    if frame.published_at.isna().any(): raise ValueError('Invalid publication date')
    frame=frame.sort_values(['published_at','id'])
    n=len(frame)
    if n<15: raise ValueError('At least 15 adjudicated examples required for a minimally usable split')
    train_end=frame.published_at.iloc[int(n*.6)]
    validation_end=frame.published_at.iloc[int(n*.8)]
    frame['split']=np.where(frame.published_at<train_end,'train',np.where(frame.published_at<validation_end,'validation','test'))
    crossing=frame.groupby('group_id').split.nunique()
    excluded_groups=set(crossing[crossing>1].index)
    frame=frame[~frame.group_id.isin(excluded_groups)].copy()
    counts={name:{label:int((g.label==label).sum()) for label in LABELS} for name,g in frame.groupby('split')}
    for name in ('train','validation','test'):
        if name not in counts or any(counts[name][label]==0 for label in LABELS):
            raise ValueError(f'{name} lacks one or more classes after leakage filtering')
    return frame,{'class_balance':counts,'ambiguous_excluded':int(ambiguous),'cross_boundary_groups_excluded':len(excluded_groups)}


def classification_report(truth,predicted):
    matrix=[[sum(a==row and b==col for a,b in zip(truth,predicted)) for col in LABELS] for row in LABELS]
    per_class={}
    for i,label in enumerate(LABELS):
        tp=matrix[i][i]; actual=sum(matrix[i]); guessed=sum(row[i] for row in matrix)
        precision=tp/guessed if guessed else 0.; recall=tp/actual if actual else 0.
        f1=2*precision*recall/(precision+recall) if precision+recall else 0.
        per_class[label]={'precision':precision,'recall':recall,'f1':f1,'support':actual}
    return {'accuracy':sum(a==b for a,b in zip(truth,predicted))/len(truth) if truth else None,
            'macro_precision':float(np.mean([m['precision'] for m in per_class.values()])),
            'macro_recall':float(np.mean([m['recall'] for m in per_class.values()])),
            'macro_f1':float(np.mean([m['f1'] for m in per_class.values()])),
            'per_class':per_class,'labels':LABELS,'confusion_matrix_true_rows_predicted_columns':matrix}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ml-predictions',type=Path)
    args=parser.parse_args()
    try: frame,manifest=grouped_split(pd.read_csv(args.dataset))
    except ValueError as exc: parser.error(str(exc))
    test=frame[frame.split=='test']; truth=test.label.tolist()
    report={'dataset_sha256':hashlib.sha256(args.dataset.read_bytes()).hexdigest(),**manifest,
            'models':{},'ml_status':'pending; no prediction artifact supplied','seed':42,
            'errors_by_id':{}}
    for name,function in [('lexicon-v1-legacy',analyze_legacy),(MODEL_VERSION,analyze_sentiment)]:
        predicted=[function(text)['label'] for text in test.text]
        report['models'][name]=classification_report(truth,predicted)
        report['errors_by_id'][name]=[{'id':str(i),'truth':a,'prediction':b} for i,a,b in zip(test.id,truth,predicted) if a!=b]
    if args.ml_predictions:
        predictions=pd.read_csv(args.ml_predictions,dtype={'id':str})
        if predictions.id.duplicated().any() or not predictions.prediction.isin(LABELS).all():parser.error('Invalid prediction IDs/labels')
        lookup=predictions.set_index('id').prediction
        if not set(test.id.astype(str)).issubset(lookup.index):parser.error('ML predictions do not cover identical test IDs')
        report['models']['optional_classifier']=classification_report(truth,[lookup[str(i)] for i in test.id])
        report['ml_status']='compared on identical held-out IDs; see separate inference manifest'
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'evaluation.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    frame[['id','group_id','published_at','split']].to_csv(args.output/'split_manifest.csv',index=False)
    print(json.dumps({'status':'evaluated permissioned human dataset','test_rows':len(test),'models':list(report['models'])}))


if __name__=='__main__':main()
