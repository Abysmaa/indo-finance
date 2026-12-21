"""UTF-8 CSV with explicit mode/context and spreadsheet-injection protection."""
from io import StringIO
import pandas as pd
import numpy as np


def safe_text(value):
    if isinstance(value,str) and value.lstrip('\ufeff \t\r\n').startswith(('=','+','-','@')):
        return "'"+value
    if isinstance(value,str) and value.startswith(('\t','\r','\n')):
        return "'"+value
    return value


def csv_text(frame, mode, start, end, unit='see column names'):
    result=frame.copy().replace([np.inf,-np.inf],None)
    for name,value in [('source_mode',mode),('period_start',start),('period_end',end),('units',unit)]:
        result[name]=str(value)
    for column in result:
        result[column]=result[column].map(safe_text)
    return '\ufeff'+result.to_csv(index=False,lineterminator='\n')
