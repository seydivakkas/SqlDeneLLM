"""Deterministic, synthetic retail fixtures; no external data."""
import csv
import random
from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal

FIELDS={'customers':['id','name','city'],'products':['id','name','category'],'orders':['id','customer_id','order_date','status'],'order_items':['id','order_id','product_id','quantity','net_amount']}
SEEDS=(42,2026)

def generate(seed):
    r=random.Random(seed)
    rows={k:[] for k in FIELDS}
    cities=['Trabzon','Ankara','İstanbul','İzmir','Gaziantep','Bursa']
    cats=['Elektronik','Kırtasiye','Ev','Giyim','Spor']
    rows['customers']=[(i,f'Müşteri {i if i!=2 else 1:04d}',r.choice(cities)) for i in range(1,1001)]
    rows['products']=[(i,f'Ürün {i:03d}',cats[(i-1)%5]) for i in range(1,251)]
    prices={i:r.randint(1000,900000) for i in range(1,251)}
    for i in range(1,14001):
        day=date(2026,1,1)+timedelta(days=r.randrange(365))
        status='cancelled' if r.random()<(0.18 if seed==42 else 0.38) else 'completed'
        if i<=4:
            day,status=[(date(2026,10,31),'completed'),(date(2026,11,1),'completed'),(date(2026,11,30),'cancelled'),(date(2026,12,1),'completed')][i-1]
        rows['orders'].append((i,r.randint(1,980),day,status))
        for j in range(1+(i-1)%4):
            p=r.randint(1,240); q=r.randint(1,8); cents=prices[p]*q
            if status=='cancelled' and i%19==0: cents*=10
            rows['order_items'].append((len(rows['order_items'])+1,i,p,q,Decimal(cents)/100))
    assert [len(rows[k]) for k in FIELDS]==[1000,250,14000,35000]
    return rows

def export(rows, folder):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    for name,fields in FIELDS.items():
        with (folder/f'{name}.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f); w.writerow(fields); w.writerows(rows[name])

def load(rows):
    import psycopg
    # Only the disposable local compose instance; never a user-supplied database.
    with psycopg.connect('postgresql://postgres:lab_admin_local@127.0.0.1:55432/sqldene') as conn:
        conn.execute('TRUNCATE lab.order_items, lab.orders, lab.products, lab.customers')
        for name,fields in FIELDS.items():
            with conn.cursor().copy(f'COPY lab.{name} ({",".join(fields)}) FROM STDIN') as cp:
                for row in rows[name]: cp.write_row(row)
        for name in FIELDS: conn.execute(f'ANALYZE lab.{name}')
