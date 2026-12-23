# %% 数据口径与环境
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

# %% 读取五张业务表，记录空值和重复行；其余四张表留在原始包
import zipfile
path=fetch('raw/olist.zip','https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce',
           '967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784')
z=zipfile.ZipFile(path)
assert z.testzip() is None
tables={}
profile=[]
for t in ['orders','customers','order_items','products','order_reviews']:
    raw=pd.read_csv(z.open('olist_'+t+'_dataset.csv'),dtype={'customer_zip_code_prefix':'string'})
    name=t.replace('order_','')
    duplicates=int(raw.duplicated().sum())
    profile.extend((name,col,str(raw[col].dtype),len(raw),raw[col].isna().sum(),
                    raw[col].nunique(),duplicates) for col in raw)
    if duplicates: raise ValueError(f'{name} 存在全行重复，需核实来源')
    tables[name]=raw
save(pd.DataFrame(profile,columns=['table','column','type','rows','missing','unique','table_duplicates']),'profile')
o,c,i,p,r=tables.values()
for df,keys in [(o,['order_id']),(c,['customer_id']),(i,['order_id','order_item_id']),(p,['product_id'])]:
    assert not df[keys].isna().any().any() and not df.duplicated(keys).any()
for child,parent in [(o.customer_id,c.customer_id),(i.order_id,o.order_id),
                     (i.product_id,p.product_id),(r.order_id,o.order_id)]:
    assert child.isin(parent).all()
assert not r[['review_id','order_id','review_answer_timestamp']].isna().any().any()
assert not r.duplicated(['order_id','review_id']).any()
assert c.customer_unique_id.notna().all() and r.review_score.between(1,5).all()
assert i.price.gt(0).all() and i.freight_value.ge(0).all()
i['cents']=(i.price*100).round().astype('int64')
assert np.allclose(i.cents/100,i.price,rtol=0,atol=1e-10)
print(i.price.describe(percentiles=[.5,.99,.999]))
print(o.order_status.value_counts())
print('重复评价订单的额外行',r.order_id.duplicated().sum())
dates=pd.to_datetime(o.order_purchase_timestamp)
print('范围',dates.min(),dates.max())
# %% 先以订单为单位建表。SQL 里的窗口函数只取最后回答的一条评价
db=sqlite3.connect('clean/olist.sqlite')
for name,df in tables.items():
    df.to_sql(name,db,index=False,if_exists='replace',chunksize=5000)
db.executescript(Path('analysis.sql').read_text(encoding='utf8'))
def query(sql):
    return pd.read_sql_query(sql,db)
f=query('SELECT * FROM fact')
selection=o.order_status.eq('delivered') & dates.between('2017-01-01','2018-08-01',inclusive='left')
assert len(f)==selection.sum()==f.order_id.nunique()
check=i.loc[i.order_id.isin(o.loc[selection,'order_id']),'cents'].sum()
assert f.cents.sum()==check
f.to_csv('clean/order_fact.csv',index=False)
print(f.isna().sum())
# %% 拆解月份和州，按明细归属品类，跨品类订单数不可求和
def group_key(dim):
    return query(f'''SELECT {dim} AS label, count(*) AS orders, sum(cents)/100.0 AS gmv,
                  round(avg(cents)/100.0,2) AS aov FROM fact GROUP BY 1''')
monthly=group_key('substr(purchased,1,7)').sort_values('label')
states=group_key('state').sort_values('gmv',ascending=False)
cat=query('SELECT * FROM categories')
for name,df in [('monthly',monthly),('states',states),('categories',cat)]:
    assert round(df.gmv.sum()*100)==check
    save(df,name)
ax=newplot('月度商品成交额  /  万巴西雷亚尔')
ax.plot(monthly.label,monthly.gmv/10000,color=blue,marker='o',ms=5,lw=2)
ax.set_xticks(range(0,len(monthly),3),monthly.label.iloc[::3])
ax.set_ylim(bottom=0)
finish('monthly')
# %% 用户键不同于订单客户键。分层阈值是教学规则，先分复购买家，再识别近期高额首单
rfm=query('SELECT * FROM rfm')
cut=rfm.monetary.quantile(.75)
rfm['segment']=np.select([rfm.frequency.ge(2)&rfm.recency.le(90),rfm.frequency.ge(2),
                         rfm.recency.le(90)&rfm.monetary.ge(cut),rfm.recency.le(90)],
                         ['近期复购','沉默复购','近期高额单次','近期其他单次'],default='沉默单次')
assert rfm.frequency.sum()==len(f)
rfm.to_csv('clean/buyers.csv',index=False)
seg=rfm.groupby('segment',as_index=False).agg(buyers=('buyer','size'),gmv=('monetary','sum'))
save(seg,'segments')
# 对每位买家观察同等90天，剔除首单太晚者，另算排除同日拆单的敏感性口径
days=pd.to_datetime(f.purchased)
first=days.groupby(f.buyer).transform('min')
span=(days-first).dt.days
eligible=first.le('2018-05-02')
base=f.loc[eligible,'buyer'].nunique()
later=f.loc[eligible & span.between(1,90),'buyer'].nunique()
# %% 配送与评价，承诺日当天送达算按时，缺失时效不推断
valid=f.transit.ge(0)&f.delay.notna()&f.score.notna()
def quality(sub):
    return sub.groupby(sub.delay.gt(0).rename('late')).agg(orders=('score','size'),
        mean_score=('score','mean'),low_rate=('score',lambda s:s.le(2).mean()),
        median_days=('transit','median')).reset_index()
q=quality(f.loc[valid])
post=quality(f.loc[valid & f.answered.ge(f.delivered)])
save(q,'quality')
save(post,'post_delivery')
ax=newplot('低评分订单占比  /  1 至 2 星')
bars=ax.bar(['按时送达','逾期送达'],100*q.low_rate,width=.48,color=[green,orange])
ax.bar_label(bars,fmt='%.1f%%',padding=5)
ax.set_ylim(0,100)
finish('quality')
summary(orders=len(f),gmv=check/100,aov=check/100/len(f),buyers=len(rfm),
        repeat=int(rfm.frequency.ge(2).sum()),cut=cut,eligible=base,later=later,
        missing=int(f.transit.isna().sum()),missing_review=int(f.score.isna().sum()),
        excluded=int((~valid).sum()),unknown=int(i.loc[i.order_id.isin(f.order_id),'product_id'].isin(
            p.loc[p.product_category_name.isna(),'product_id']).sum()))
# %% 独立重建订单与最新评价。逐单、逐月、全期对账并模拟直接连接
db.executescript(Path('audit.sql').read_text(encoding='utf8'))
audit=query('SELECT * FROM audit_orders')
assert len(audit)==len(f)==audit.order_id.nunique() and audit.failed.sum()==0
aud_month=audit.groupby('month').agg(orders=('order_id','size'),raw_cents=('baseline','sum'),
    fact_cents=('cents','sum'),failed=('failed','sum'),no_review=('n_reviews',lambda x:(x==0).sum()),
    multi_review=('n_reviews',lambda x:(x>1).sum())).reset_index()
aud_month['diff']=aud_month.fact_cents-aud_month.raw_cents
assert len(aud_month)==19 and aud_month['diff'].eq(0).all()
save(aud_month,'reconciliation')
naive=query("""SELECT count(*) AS n,sum(i.cents) AS cents FROM scope_check s
 JOIN items i USING(order_id) LEFT JOIN reviews r USING(order_id)""").iloc[0]
extra=int((audit.cents*(audit.n_reviews-1).clip(lower=0)).sum())
assert int(naive.cents)-check==extra
# 评价编号可能跨订单重复，不能全局删重。用回答时间与 ID 共同确定顺序
qa=dict(item_rows=int(audit.n_items.sum()),naive_rows=int(naive.n),naive_cents=int(naive.cents),
    extra_cents=extra,multi=int((audit.n_reviews>1).sum()),unmatched=int((audit.n_reviews==0).sum()),
    lost_inner_cents=int(audit.loc[audit.n_reviews==0,'cents'].sum()),failed=int(audit.failed.sum()),
    cross_order_review_ids=int((r.groupby('review_id').order_id.nunique()>1).sum()),
    tied_times=int(r[r.order_id.isin(f.order_id)].duplicated(['order_id','review_answer_timestamp']).sum()))
print(qa)
# %% 成交额增量用对称拆分，交互项各分一半。用整数分算总额，末端才舍入
from fractions import Fraction
daily=f.groupby('purchased').agg(cents=('cents','sum'),orders=('order_id','size')).reset_index()
daily['month']=daily.purchased.str[:7]
save(daily,'daily')
def bridge(d0,d1):
    n0,n1=int(d0.orders.sum()),int(d1.orders.sum())
    v0,v1=int(d0.cents.sum()),int(d1.cents.sum())
    a0,a1=Fraction(v0,n0),Fraction(v1,n1)
    vol=(n1-n0)*(a1+a0)/2
    ticket=(a1-a0)*(n0+n1)/2
    assert vol+ticket==v1-v0
    return dict(month=d1.month.iloc[0],base=v0/100,current=v1/100,delta=(v1-v0)/100,
        volume=float(vol/100),ticket=float(ticket/100),vol_pp=float(vol/v0*100),
        ticket_pp=float(ticket/v0*100),growth=v1/v0-1,order_change=n1/n0-1,aov_change=float(a1/a0-1))
periods=[d for _,d in daily.groupby('month')]
steps=pd.DataFrame([bridge(u,v) for u,v in zip(periods,periods[1:])])
save(steps,'bridge')
m0,m1=[daily[daily.month==label] for label in ['2017-10','2017-11']]
assert len(m0)==31 and len(m1)==30
nov=bridge(m0,m1)
peak=m1.loc[m1.cents.idxmax(),'purchased']
def rate(d):return d.cents.mean()/100
def exclude(d,k):return d.sort_values(['cents','purchased'],ascending=[False,True]).iloc[k:]
sensitivity=[]
for k0,k1 in [(0,0),(0,1),(1,1),(3,3),(7,7)]:
    u,v=exclude(m0,k0),exclude(m1,k1)
    sensitivity.append([k0,k1,len(u),len(v),rate(u),rate(v),rate(v)/rate(u)-1])
save(pd.DataFrame(sensitivity,columns=['trim_oct','trim_nov','n_oct','n_nov','oct_daily','nov_daily','growth']),'trim')
# 同一品类以商品行计价。新品类和消失的品类都保留
cat_bridge=query("""WITH base AS (
 SELECT coalesce(p.product_category_name,'unknown') AS category,substr(f.purchased,1,7) AS m,i.cents
 FROM fact f JOIN items i USING(order_id) JOIN products p USING(product_id)
 WHERE f.purchased BETWEEN '2017-10-01' AND '2017-11-30')
 SELECT category,sum(CASE WHEN m='2017-10' THEN cents ELSE 0 END) AS oct_cents,
 sum(CASE WHEN m='2017-11' THEN cents ELSE 0 END) AS nov_cents FROM base GROUP BY category""")
cat_bridge['delta_cents']=cat_bridge.nov_cents-cat_bridge.oct_cents
cat_bridge=cat_bridge.sort_values(['delta_cents','category'],ascending=[False,True])
assert (cat_bridge.oct_cents.sum(),cat_bridge.nov_cents.sum())==(m0.cents.sum(),m1.cents.sum())
cat_bridge['share']=cat_bridge.delta_cents/cat_bridge.delta_cents.sum()
save(cat_bridge,'category_bridge')
# 对比全状态有商品行的订单，检查送达筛选对环比的影响
all_status=query("""SELECT substr(o.order_purchase_timestamp,1,7) AS month,o.order_status,
 count(distinct o.order_id) AS orders,sum(i.cents) AS cents
 FROM orders o JOIN items i USING(order_id)
 WHERE o.order_purchase_timestamp>='2017-10-01' AND o.order_purchase_timestamp<'2017-12-01'
 GROUP BY 1,2""")
save(all_status,'status_bridge')
total=all_status.groupby('month').cents.sum()
details=dict(qa=qa,nov=nov,peak=peak,trim1=sensitivity[1][-1],trim3=sensitivity[3][-1],
             trim7=sensitivity[4][-1],top3=cat_bridge.share.head(3).sum(),all_status=total.iloc[1]/total.iloc[0]-1)
Path('output/growth.json').write_text(json.dumps(details,indent=2,default=float),encoding='utf8')
print(details)
ax=newplot('2017 年 11 月商品成交额变化  /  万巴西雷亚尔')
bars=ax.bar(['10 月','订单量贡献','客单价贡献','11 月'],
   [nov[k]/10000 for k in ['base','volume','ticket','current']],
   bottom=[0,nov['base']/10000,(nov['base']+nov['volume'])/10000,0],color=[blue,green,orange,blue],width=.58)
ax.bar_label(bars,labels=[f"{nov[k]/10000:.2f}" for k in ['base','volume','ticket','current']],label_type='center',color='white',weight='bold')
ax.set_ylim(0,115)
finish('bridge')
db.close()
