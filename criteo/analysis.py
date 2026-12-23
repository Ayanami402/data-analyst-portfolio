# %% 从用户分组出发。转化为主指标，访问为探索项，曝光不能替代分组
from pathlib import Path
import sqlite3, hashlib, urllib.request, os, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
if '__file__' in globals():
    os.chdir(Path(__file__).resolve().parent)
for folder in ('clean','output'):
    Path(folder).mkdir(exist_ok=True)
plt.rcParams.update({'font.sans-serif':['Microsoft YaHei','Noto Sans CJK SC','SimHei','DejaVu Sans'],
                     'axes.unicode_minus':False, 'axes.spines.top':False,'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'font.size':11,
                     'text.color':'#132f48','xtick.color':'#41566c','ytick.color':'#41566c'})
blue, green, orange='#174978','#00776d','#bb511d'
def fetch(name,url,digest):
    path=Path(name)
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        urllib.request.urlretrieve(url,path)
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==digest, '源文件版本变化，请核对来源'
    return path
def save(df,name):
    df.to_csv('output/'+name+'.csv',index=False,encoding='utf-8-sig')
    print(name,df.head(6).to_string(index=False),sep='\n')
def newplot(title):
    fig,ax=plt.subplots(figsize=(9,3.7),layout='constrained')
    ax.set_title(title,loc='left',pad=16,weight='bold',fontsize=15)
    ax.set_axisbelow(True)
    ax.grid(axis='y',color='#e3ebf1')
    return ax
def finish(name):
    plt.savefig('output/'+name+'.png',dpi=300,facecolor='white')
    plt.close()
def summary(**d):
    Path('output/results.json').write_text(json.dumps(d,ensure_ascii=False,indent=2,default=float),encoding='utf8')
    print(d)

from scipy.stats import norm
import gzip
path=fetch('criteo.csv.gz','https://huggingface.co/datasets/criteo/criteo-uplift/resolve/main/criteo-research-uplift-v2.1.csv.gz?download=true',
           '2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc')
# %% 逐块校验并汇总。仅在二元域检查后转成 int8，避免非法值溢出后被接受
from time import perf_counter
from itertools import product
import platform
cols=['treatment','conversion','visit','exposure']
features=[f'f{i}' for i in range(12)]
chunk_size=int(os.getenv('CRITEO_CHUNK','250000'))
if chunk_size<1: raise ValueError('CRITEO_CHUNK 必须为正整数')
def validate(df):
    if list(df.columns)!=features+cols or not np.isfinite(df.to_numpy()).all():
        raise ValueError('列顺序、缺失或非有限值异常')
    if not df[cols].isin([0,1]).all().all():
        raise ValueError('非二元标记')
    return df[cols].astype('int8')
def combine(old,x):
    # Chan 分块合并均值和中心平方和，避免 E(X²)-E(X)² 近似相减
    n,mu,m2=old
    k=len(x)
    if not k: return old
    # 将同一特征的样本放在连续内存上，利用 NumPy 配对求和减小舍入偏差
    x=np.ascontiguousarray(x.T)
    b=x.mean(axis=1)
    return n+k,mu+(b-mu)*(k/(n+k)),m2+((x-b[:,None])**2).sum(axis=1)+(b-mu)**2*(n*k/(n+k))
states=[(0,np.zeros(12),np.zeros(12)) for _ in range(2)]
counts=np.zeros(16,dtype=np.int64)
start=perf_counter()
log=[]
temp=Path('clean/events.tmp.gz')
with gzip.open(temp,'wt',encoding='ascii',compresslevel=2) as file:
    with pd.read_csv(path,chunksize=chunk_size,dtype='float64',on_bad_lines='error') as reader:
        for j,df in enumerate(reader):
            d=validate(df)
            d.to_csv(file,index=False,header=(j==0))
            code=d.to_numpy() @ np.array([8,4,2,1],dtype='int8')
            counts+=np.bincount(code,minlength=16)
            x=df[features].to_numpy()
            for t in (0,1):
                states[t]=combine(states[t],x[d.treatment.to_numpy()==t])
            log.append((j+1,len(df),int(counts.sum()),int(df.memory_usage(index=True,deep=True).sum()),perf_counter()-start))
            del df,d,x,code
elapsed=perf_counter()-start
joint=pd.DataFrame(list(product([0,1],repeat=4)),columns=cols)
joint['n']=counts
joint=joint[joint.n>0].reset_index(drop=True)
assert counts.sum()==13979592 and sum(v[0] for v in states)==counts.sum()
# 独立路径用不同分块和 groupby 重读清洗产物，校验所有联合频数
recheck=pd.concat([d.groupby(cols).size() for d in pd.read_csv(temp,chunksize=137111,dtype='int8')]).groupby(level=[0,1,2,3]).sum()
assert joint.set_index(cols).n.to_dict()==recheck.to_dict()
temp.replace('clean/events.csv.gz')
save(joint,'joint')
chunks=pd.DataFrame(log,columns=['block','rows','cumulative','frame_bytes','seconds_elapsed'])
save(chunks,'chunks')
means=pd.DataFrame({t:mu for t,(n,mu,m2) in enumerate(states)},index=features)
var=pd.DataFrame({t:m2/(n-1) for t,(n,mu,m2) in enumerate(states)},index=features)
means['smd']=(means[1]-means[0])/np.sqrt(var.mean(axis=1))
assert np.isfinite(means.smd).all()
save(means.rename_axis('feature').reset_index(),'balance')
run=dict(chunk_size=chunk_size,chunks=len(log),rows=int(counts.sum()),seconds=elapsed,
         peak_input_frame_mib=int(chunks.frame_bytes.max())/2**20,compressed_bytes=path.stat().st_size,
         python=platform.python_version(),pandas=pd.__version__,numpy=np.__version__,system=platform.system())
Path('output/run.json').write_text(json.dumps(run,indent=2),encoding='utf8')
print(run)
# %% 校验分母，计算两组比例和广告覆盖率
g=joint.copy()
for col in cols[1:]:
    g[col]=g[col]*g.n
g=g.groupby('treatment').sum()
for col in cols[1:]:
    g[col+'_rate']=g[col]/g.n
save(g.reset_index(),'groups')
# %% 双侧合并方差 z 检验，区间采用非合并标准误，单位为比例
n0,n1=g.n
def inference(metric):
    x0,x1=g[metric]
    a,b=x0/n0,x1/n1
    pooled=(x0+x1)/(n0+n1)
    se0=np.sqrt(pooled*(1-pooled)*(1/n0+1/n1))
    se=np.sqrt(a*(1-a)/n0+b*(1-b)/n1)
    z=(b-a)/se0
    lo,hi=b-a+norm.ppf([.025,.975])*se
    return [metric,a,b,b-a,lo,hi,b/a-1,z,2*norm.sf(abs(z)),np.log(2)/np.log(10)+norm.logsf(abs(z))/np.log(10)]
test=pd.DataFrame([inference(m) for m in ('conversion','visit')],columns=['metric','control','treatment','difference','lo','hi','relative','z','p','log10p'])
test.loc[test.p.eq(0),'p']=np.nan  # 尾概率下溢时只报告 log10p
save(test,'test')
# %% ITT 口径的样本差异。抽样比未知，做反推情景而非估算真实增量
from scipy.stats import chi2_contingency
across=int(joint.query('treatment==0 and exposure==1').n.sum())
no_visit=int(joint.query('conversion==1 and visit==0').n.sum())
assert across==no_visit==0
n0,n1=map(int,g.n)
x0,x1=map(int,g.conversion)
assert (n0,n1)==tuple(st[0] for st in states)
p0,p1=x0/n0,x1/n1
row=test.iloc[0]
# 皮尔逊 2x2 检验，独立核对双侧合并方差 z 检验
chi=chi2_contingency([[x0,n0-x0],[x1,n1-x1]],correction=False)
assert np.isclose(chi.statistic,row.z**2) and np.isclose(chi.pvalue,row.p,rtol=1e-8,atol=0)
def wilson(x,n):
    p=x/n
    z=norm.ppf(.975)
    scale=1+z*z/n
    return (p+z*z/(2*n)+np.array([-1,1])*z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)))/scale
l0,u0=wilson(x0,n0)
l1,u1=wilson(x1,n1)
newcombe=[p1-p0-np.hypot(p1-l1,u0-p0),p1-p0+np.hypot(u1-p1,p0-l0)]
# s_t = 组内转化者入样概率 / 未转化者入样概率。样本 odds = 原 odds × s_t
def undo(p,s):
    return p/(s*(1-p)+p)
odds_ratio=(x1/(n1-x1))/(x0/(n0-x0))
scenarios=[]
for s0,ratio in [(1,1),(2,1),(1,1.25),(1,1.5),(1,odds_ratio),(1,2)]:
    a0,a1=undo(p0,s0),undo(p1,s0*ratio)
    diff=a1-a0
    if abs(diff)<1e-15:diff=0.
    # 仅作等毛利、每人一次转化情景，标准化到每万人、每次转化一单位贡献毛利
    scenarios.append([s0,s0*ratio,ratio,a0,a1,diff*10000,diff*10000 if diff>=0 else np.nan])
sens=pd.DataFrame(scenarios,columns=['s0','s1','relative_selection','implied_control','implied_treatment','diff_per_10k','break_even_margin_units_per_10k'])
assert sens.iloc[-2].diff_per_10k==0 and sens.iloc[-1].diff_per_10k<0
save(sens,'selection')
design=dict(control_exposed=across,conversion_without_visit=no_visit,share=n1/(n0+n1),
            srm='not identifiable from rounded release share; need planned allocation by trial',
            largest_smd_feature=means.smd.abs().idxmax(),max_abs_smd=float(means.smd.abs().max()),
            exposed_conversion=int(joint.query('exposure==1 and conversion==1').n.sum())/int(g.exposure.iloc[1]),
            exposure_rate=float(g.exposure_rate.iloc[1]),odds_ratio=odds_ratio,
            per10k=10000*(p1-p0),wald_per10k=[row.lo*10000,row.hi*10000],
            newcombe_per10k=[v*10000 for v in newcombe],chi2=chi.statistic,chi2_p=chi.pvalue)
Path('output/design.json').write_text(json.dumps(design,indent=2),encoding='utf8')
print(design)
ax=newplot('抽样敏感性情景  /  对照组入样比固定为 1')
grid=np.linspace(1,2,201)
ax.plot(grid,(undo(p1,grid)-p0)*10000,color=blue,lw=2.5)
ax.axhline(0,color='#7893a1',lw=1)
ax.scatter([odds_ratio],[0],color=orange,s=48,zorder=3)
ax.annotate(f'差异为零  {odds_ratio:.3f}',(odds_ratio,0),xytext=(10,18),textcoords='offset points')
ax.set_ylabel('反推差值（人 / 万人）')
ax.set_xlabel('资格组与对照组的相对入样比')
finish('selection')
# %% 规划示例。假设基线0.25%，最小有意义增量0.03个百分点，按实际样本比例分配
a,b=.0025,.0028
k=n1/n0
pool=(a+k*b)/(1+k)
need0=int(np.ceil(((norm.ppf(.975)*np.sqrt(pool*(1-pool)*(1+1/k))+
                   norm.ppf(.80)*np.sqrt(a*(1-a)+b*(1-b)/k))/(b-a))**2))
need1=int(np.ceil(k*need0))
summary(need0=need0,need1=need1,share=n1/(n0+n1),max_smd=means.smd.abs().max(),
        cross=int(g.exposure.iloc[0]))
# %% 将差值换算到每万名分组用户，避免把相对变化当成百分点
ax=newplot('样本内转化率  /  每万名分组用户的转化人数')
bars=ax.bar(['对照组','广告资格组'],g.conversion_rate*10000,width=.45,color=[blue,green])
ax.bar_label(bars,fmt='%.2f',padding=4)
ax.set_ylim(0,g.conversion_rate.max()*12500)
finish('conversion')
ax=newplot('匿名特征的标准化均值差  /  广告资格组减对照组')
ax.scatter(means.index,means.smd,s=55,color=blue)
ax.axhline(0,color=green)
finish('balance')

