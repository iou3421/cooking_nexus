"""Cooking Nexus instructor audit: 60 checks; run from backend/.
Adapted from the original audit by isolating the database in a new temporary
folder, using a random local test signing key, and returning a failure exit code.
No production connection, no live HTTP calls, no real LLM.
"""
import os, sys, datetime, tempfile, secrets
from pathlib import Path
backend = Path.cwd()
if not (backend / "app" / "main.py").is_file():
    raise SystemExit("Run this script from the backend directory.")
sys.path.insert(0, str(backend))
temp_db = tempfile.TemporaryDirectory(prefix="cooking-nexus-audit-")
from sqlalchemy.engine import URL
url = URL.create("sqlite", database=str(Path(temp_db.name) / "audit.db"))
os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),
                  JWT_SECRET=secrets.token_urlsafe(48), COOKIE_SECURE="true",
                  ALLOWED_ORIGINS="https://frontend.example", LLM_ENABLED="false")
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine,SessionLocal
from app.models import User,Recipe,Notification
from app.seed import main as seed
from app import config
from sqlalchemy import select,func
import jwt
if engine.dialect.name != "sqlite" or Path(engine.url.database).resolve() != (Path(temp_db.name) / "audit.db").resolve():
    raise RuntimeError("Refusing to run audit against a non-temporary database.")
Base.metadata.create_all(engine)
seed()
results=[]
def check(name,actual,expected):
 ok=actual==expected; results.append(ok); print(('PASS' if ok else 'FAIL'),name, 'actual:', str(actual)[:160], 'expected:',str(expected)[:160],flush=True)
def user(name):
 c=TestClient(app,base_url='https://testserver',raise_server_exceptions=False); d={'email':name+'@example.com','password':'a-good-password','display_name':name}; check(name+' register',c.post('/auth/register',json=d).status_code,201); r=c.post('/auth/login',json=d); check(name+' login',r.status_code,200); return c,r
A,ar=user('alice'); B,br=user('bob'); U=TestClient(app,base_url='https://testserver',raise_server_exceptions=False)
check('cookie flags',all(x in ar.headers['set-cookie'].lower() for x in ['httponly','secure','samesite=lax']),True)
check('no token in login response',set(ar.json()),{'id','email','display_name','dietary_preferences'})
for method,path,body in [('get','/notifications',None),('patch','/notifications/read-all',None),('patch','/notifications/1/read',None),('post','/recipes/discover',{}),('post','/community/recipes',{'title':'x'}),('post','/pantry',{'name':'x','quantity':1}),('get','/recipes/1',None),('delete','/favorites/1',None)]:
 check('anonymous '+method+' '+path,U.request(method,path,**({'json':body} if body is not None else {})).status_code,401)
for name,tok in [('modified signature',A.cookies.get('cn_session').rsplit('.',1)[0]+'.invalid'),('expired',jwt.encode({'sub':str(ar.json()['id']),'ver':0,'exp':datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=5)},config.JWT_SECRET,algorithm='HS256')),('invalid sub',jwt.encode({'sub':'x','ver':0},config.JWT_SECRET,algorithm='HS256'))]:
 check(name,TestClient(app,base_url='https://testserver',cookies={'cn_session':tok},raise_server_exceptions=False).get('/me').status_code,401)
check('hostile origin write',A.post('/pantry',json={'name':'test','quantity':1},headers={'Origin':'https://evil.example'}).status_code,403)
check('null origin write',A.post('/pantry',json={'name':'test','quantity':1},headers={'Origin':'null'}).status_code,403)
check('allowed origin write',A.post('/pantry',json={'name':'test','quantity':1},headers={'Origin':'https://frontend.example'}).status_code,201)
for origin in ['https://evil.example','https://frontend.example']:
 r=U.options('/pantry',headers={'Origin':origin,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'}); check('CORS '+origin,r.headers.get('access-control-allow-origin'),origin if 'frontend' in origin else None)
check('SQL injection login',U.post('/auth/login',json={'email':"' OR 1=1 --",'password':'xxx'}).status_code,401)
check('SQL injection as pantry literal',A.post('/pantry',json={'name':"' OR 1=1 --",'quantity':1}).status_code,201)
check('infinite quantity',A.post('/pantry',json={'name':'infinite','quantity':'Infinity'}).status_code,422)
check('infinite shopping quantity',A.post('/shopping-list',json={'name':'infinite','quantity':'Infinity'}).status_code,422)
check('invalid expiry',A.post('/pantry',json={'name':'x','quantity':1,'expiration_date':'garbage'}).status_code,422)
check('long title',A.post('/community/recipes',json={'title':'a'*121}).status_code,422)
check('oversized single instruction',A.post('/community/recipes',json={'title':'oversize','instructions':['a'*100000]}).status_code,422)
check('profile mass assignment',A.patch('/me',json={'id':br.json()['id'],'email':'hijacked@example.com','token_version':999,'display_name':'alice'}).json()['id'],ar.json()['id'])
r=A.post('/community/recipes',json={'title':'Audit dish','ingredients':[{'name':'rice'}],'instructions':['Cook rice'],'author_user_id':br.json()['id'],'is_published':True,'source_type':'cookbook'}); p=r.json(); rid=p['id']; path=f'/community/recipes/{rid}'; check('recipe ownership injection ignored',(p['author_user_id'],p['is_published'],p['source_type']),(ar.json()['id'],False,'community'))
check('draft favorite denied',B.post(f'/favorites/{rid}').status_code,404); check('draft comment denied',B.post(path+'/comments',json={'body':'hi'}).status_code,404)
check('publish',A.post(path+'/publish',json={'is_published':True}).status_code,200)
check('like',B.post(path+'/like').status_code,200); check('like repeated',B.post(path+'/like').status_code,200); check('comment',B.post(path+'/comments',json={'body':'<script>alert(1)</script>'}).status_code,201)
check('self like',A.post(path+'/like').status_code,200); check('self comment',A.post(path+'/comments',json={'body':'own'}).status_code,201)
ns=A.get('/notifications').json(); check('notifications types and no duplicate/self',sorted(n['type'] for n in ns),['comment','like']); check('unread all',all(not n['is_read'] for n in ns),True); check('other user cannot read list',B.get('/notifications').json(),[]); nid=ns[0]['id']; check('other user cannot mark read',B.patch(f'/notifications/{nid}/read').status_code,404); check('other mark all does not affect owner',B.patch('/notifications/read-all').status_code,200); check('still unread',all(not n['is_read'] for n in A.get('/notifications').json()),True); check('owner marks one',A.patch(f'/notifications/{nid}/read').status_code,200); check('one unread',sum(not n['is_read'] for n in A.get('/notifications').json()),1); check('owner marks all',A.patch('/notifications/read-all').status_code,200); check('none unread',sum(not n['is_read'] for n in A.get('/notifications').json()),0)
check('published favorite',B.post(f'/favorites/{rid}').status_code,201); check('unpublish',A.post(path+'/publish',json={'is_published':False}).status_code,200); check('unpublished access denied',B.get(f'/recipes/{rid}').status_code,404); check('unpublished favorite hidden',B.get('/favorites').json(),[]); check('unpublished like denied',B.post(path+'/like').status_code,404); check('delete owner recipe',A.delete(path).status_code,204); check('notification cascade',A.get('/notifications').json(),[])
# signed token without required claims (test with known local test key, not a remote forgery)
check('signed token without expiry rejected',TestClient(app,base_url='https://testserver',cookies={'cn_session':jwt.encode({'sub':str(ar.json()['id']),'ver':0},config.JWT_SECRET,algorithm='HS256')},raise_server_exceptions=False).get('/me').status_code,401)
# importer isolated, run twice, count
import app.import_cookbook as imp
sys.argv=['import_cookbook','data/cookbooks/practical_cooking.json']; imp.main()
with SessionLocal() as s: count=s.scalar(select(func.count()).select_from(Recipe).where(Recipe.source_type=='cookbook'))
print('IMPORTED',count); check('cookbook loaded',count>500,True)
imp.main()
with SessionLocal() as s: check('import repeat no duplicates',s.scalar(select(func.count()).select_from(Recipe).where(Recipe.source_type=='cookbook')),count)
r=A.post('/recipes/discover',json={'search':'breakfast cocoa'}); check('imported recipe discoverable',any(x['title']=='Breakfast Cocoa' for x in r.json()),True)
print('TOTAL',len(results),'PASSED',sum(results),'FAILED',len(results)-sum(results))
engine.dispose()
temp_db.cleanup()
sys.exit(0 if all(results) else 1)
