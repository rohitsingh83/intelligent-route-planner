import sys,time,urllib.request,re,concurrent.futures as cf,io
import pyarrow.parquet as pq, pyarrow as pa, pyarrow.compute as pc
B="https://overturemaps-us-west-2.s3.amazonaws.com/"; REL="release/2026-12-16.0/"
class H(io.RawIOBase):
    def __init__(s,url,size): s.u=url;s.n=size;s.p=0
    def readable(s):return True
    def seekable(s):return True
    def tell(s):return s.p
    def seek(s,o,w=0): s.p=o if w==0 else s.p+o if w==1 else s.n+o; return s.p
    def read(s,n=-1):
        if n<0:n=s.n-s.p
        if n==0:return b""
        for t in range(5):
            try:
                d=urllib.request.urlopen(urllib.request.Request(s.u,headers={"Range":f"bytes={s.p}-{s.p+n-1}"}),timeout=120).read();break
            except Exception as e:
                if t==4: raise
                time.sleep(2**t)
        s.p+=len(d);return d
def ls(prefix):
    x=urllib.request.urlopen(B+"?list-type=2&max-keys=1000&prefix="+prefix).read().decode()
    return [(k,int(z)) for k,z in re.findall(r"<Key>([^<]*)</Key>.*?<Size>(\d+)</Size>",x) if k.endswith("parquet")]
X0,Y0,X1,Y1=[float(v) for v in sys.argv[3].split(",")]
def one(a):
    k,z=a; f=pq.ParquetFile(H(B+k,z)); md=f.metadata
    ix={md.schema.column(i).path:i for i in range(md.num_columns)}
    g=[]
    for r in range(md.num_row_groups):
        s=lambda c:md.row_group(r).column(ix["bbox."+c]).statistics
        if s("xmin").min<=X1 and s("xmax").max>=X0 and s("ymin").min<=Y1 and s("ymax").max>=Y0: g.append(r)
    if not g:return None
    t=f.read_row_groups(g); b=t["bbox"].combine_chunks()
    m=pc.and_(pc.and_(pc.less_equal(b.field("xmin"),X1),pc.greater_equal(b.field("xmax"),X0)),pc.and_(pc.less_equal(b.field("ymin"),Y1),pc.greater_equal(b.field("ymax"),Y0)))
    return t.filter(m)
fs=ls(REL+sys.argv[1]); print(len(fs),"files")
with cf.ThreadPoolExecutor(16) as ex: ts=[t for t in ex.map(one,fs) if t is not None and len(t)]
t=pa.concat_tables(ts,promote_options="permissive"); pq.write_table(t,sys.argv[2]); print(t.num_rows,t.schema.names)
