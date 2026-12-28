"""Profile CSV/TSV structure without outputting cell values."""
from __future__ import annotations
import argparse, csv, datetime as dt, decimal, json, sys
from pathlib import Path
from typing import Any, TextIO
DELIMITERS={"comma":",","tab":"\t","semicolon":";","pipe":"|"}
class ProfileError(ValueError): pass

def _encoding(path:Path,requested:str)->str:
    if requested!="auto": return requested
    with path.open("rb") as f: prefix=f.read(4)
    if prefix.startswith(b"\xef\xbb\xbf"): return "utf-8-sig"
    if prefix.startswith(b"\xff\xfe\x00\x00") or prefix.startswith(b"\x00\x00\xfe\xff"): return "utf-32"
    if prefix.startswith(b"\xff\xfe") or prefix.startswith(b"\xfe\xff"): return "utf-16"
    return "utf-8"

def _dialect(stream:TextIO,requested:str)->csv.Dialect:
    sample=stream.read(65536); stream.seek(0)
    if requested!="auto":
        class Fixed(csv.excel): delimiter=DELIMITERS[requested]
        return Fixed()
    try: return csv.Sniffer().sniff(sample,delimiters=",\t;|")
    except csv.Error:
        class Default(csv.excel): delimiter=","
        return Default()

def _kind(value:str)->str:
    v=value.strip()
    if not v: return "blank"
    if v.casefold() in {"true","false","yes","no"}: return "boolean"
    try: int(v); return "integer"
    except ValueError: pass
    try:
        number=decimal.Decimal(v)
        if number.is_finite(): return "decimal"
    except decimal.InvalidOperation: pass
    try: dt.date.fromisoformat(v); return "date"
    except ValueError: pass
    try: dt.datetime.fromisoformat(v.replace("Z","+00:00")); return "datetime"
    except ValueError: return "text"

def profile(path:str|Path,*,delimiter:str="auto",encoding:str="auto",has_header:bool=True,distinct_limit:int=100000,distinct_memory_limit:int=64*1024*1024)->dict[str,Any]:
    p=Path(path)
    if not p.is_file(): raise ProfileError("input must be an existing file")
    if delimiter not in ("auto",*DELIMITERS): raise ProfileError("unsupported delimiter")
    if distinct_limit<1: raise ProfileError("distinct_limit must be at least one")
    if distinct_memory_limit<1: raise ProfileError("distinct_memory_limit must be at least one byte")
    codec=_encoding(p,encoding)
    try: stream=p.open("r",encoding=codec,newline="")
    except (OSError,LookupError) as exc: raise ProfileError(str(exc)) from exc
    with stream:
        dialect=_dialect(stream,delimiter)
        reader=csv.reader(stream,dialect,strict=True)
        try: first=next(reader)
        except StopIteration: return {"file":str(p),"encoding":codec,"delimiter":dialect.delimiter,"has_header":has_header,"rows":0,"columns":[],"row_width_mismatches":0,"extra_fields":0,"missing_fields":0,"complete":True,"error":None}
        except (csv.Error,UnicodeError) as exc: raise ProfileError(f"cannot parse first record: {exc}") from exc
        if has_header:
            names=[name if name else f"column_{i+1}" for i,name in enumerate(first)]
            initial_rows=[]
        else:
            names=[f"column_{i+1}" for i in range(len(first))]
            initial_rows=[first]
        columns=[{"index":i+1,"name":name,"non_empty":0,"blank":0,"distinct_count":0,"distinct_exact":True,"types":{k:0 for k in ("boolean","integer","decimal","date","datetime","text")},"_seen":set(),"_seen_bytes":0} for i,name in enumerate(names)]
        rows=0; width_mismatches=0; extra_fields=0; missing_fields=0; error=None
        def ensure_width(width:int)->None:
            while width>len(columns):
                index=len(columns)+1
                columns.append({"index":index,"name":f"extra_{index-len(names)}","non_empty":0,"blank":0,"distinct_count":0,"distinct_exact":True,"types":{k:0 for k in ("boolean","integer","decimal","date","datetime","text")},"_seen":set(),"_seen_bytes":0})
        def consume(row:list[str])->None:
            nonlocal rows,width_mismatches,extra_fields,missing_fields
            rows+=1
            if len(row)!=len(names): width_mismatches+=1
            if len(row)>len(names): extra_fields+=len(row)-len(names); ensure_width(len(row))
            if len(row)<len(names): missing_fields+=len(names)-len(row)
            for i,value in enumerate(row):
                col=columns[i]; kind=_kind(value)
                if kind=="blank": col["blank"]+=1; continue
                col["non_empty"]+=1
                if kind in col["types"]: col["types"][kind]+=1
                seen=col["_seen"]
                if value not in seen:
                    value_size=sys.getsizeof(value)
                    if len(seen)<distinct_limit and col["_seen_bytes"]+value_size<=distinct_memory_limit:
                        seen.add(value); col["_seen_bytes"]+=value_size
                    else: col["distinct_exact"]=False
        for row in initial_rows: consume(row)
        try:
            for row in reader: consume(row)
        except (csv.Error,UnicodeError) as exc: error=f"parse stopped near physical line {reader.line_num}: {exc}"
        result_columns=[]
        for col in columns:
            result_columns.append({k:v for k,v in col.items() if not k.startswith("_")} | {"distinct_count":len(col["_seen"]),"distinct_memory_bytes":col["_seen_bytes"]})
        return {"file":str(p),"encoding":codec,"delimiter":dialect.delimiter,"has_header":has_header,"rows":rows,"columns":result_columns,"row_width_mismatches":width_mismatches,"extra_fields":extra_fields,"missing_fields":missing_fields,"distinct_limit":distinct_limit,"distinct_memory_limit":distinct_memory_limit,"complete":error is None,"error":error}

def main(argv:list[str]|None=None)->int:
    p=argparse.ArgumentParser(description="Summarize CSV structure without printing field values.")
    p.add_argument("file"); p.add_argument("--delimiter",choices=("auto",*DELIMITERS),default="auto")
    p.add_argument("--encoding",default="auto",help="auto, utf-8, utf-8-sig, utf-16, cp1252, etc.")
    p.add_argument("--no-header",action="store_true"); p.add_argument("--distinct-limit",type=int,default=100000); p.add_argument("--distinct-memory-limit",type=int,default=64*1024*1024,help="maximum retained unique-string memory per column in bytes")
    p.add_argument("--format",choices=("text","json"),default="text")
    a=p.parse_args(argv)
    try: report=profile(a.file,delimiter=a.delimiter,encoding=a.encoding,has_header=not a.no_header,distinct_limit=a.distinct_limit,distinct_memory_limit=a.distinct_memory_limit)
    except (OSError,ProfileError,UnicodeError) as exc:
        if a.format=="json": print(json.dumps({"file":a.file,"error":str(exc)},ensure_ascii=True,indent=2))
        else: print(f"error: {exc}",file=sys.stderr)
        return 2
    if a.format=="json": print(json.dumps(report,ensure_ascii=True,indent=2))
    else:
        print(f"rows={report['rows']} columns={len(report['columns'])} delimiter={report['delimiter']!r} encoding={report['encoding']}")
        for col in report["columns"]:
            print(f"{col['index']}. {col['name']}: non-empty={col['non_empty']} blank={col['blank']} distinct>={col['distinct_count']} exact={col['distinct_exact']} types={col['types']}")
        if report["row_width_mismatches"]: print(f"row width mismatches={report['row_width_mismatches']} (extra={report['extra_fields']}, missing={report['missing_fields']})")
        if report["error"]: print("incomplete: "+report["error"],file=sys.stderr)
    return 1 if not report["complete"] else 0
if __name__=="__main__": raise SystemExit(main())
