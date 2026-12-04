import os, io, csv, calendar
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_from_directory, Response, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect, generate_csrf, CSRFError
from werkzeug.security import generate_password_hash, check_password_hash
from .models import db, Owner, Record, Audit
from .services.jornada import EVENTOS, planned_minutes, calculate, money_cents
from .services import biometria, integracoes

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
DEFAULT={'entrada':'08:00','saida':'17:00','intervalo':60,'dias':[0,1,2,3,4],'feriados':False}

def create_app(config=None):
    app=Flask(__name__,static_folder=str(ROOT/'frontend'),static_url_path='/assets')
    uri=os.getenv('DATABASE_URL') or 'sqlite:///'+str(ROOT/'data'/'centralia.db')
    if uri.startswith('postgres://'): uri='postgresql://'+uri[len('postgres://'):]
    app.config.update(SECRET_KEY=os.getenv('SECRET_KEY'),SQLALCHEMY_DATABASE_URI=uri,SQLALCHEMY_TRACK_MODIFICATIONS=False,MAX_CONTENT_LENGTH=4*1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE')=='1',PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    if config: app.config.update(config)
    if not app.secret_key or len(app.secret_key)<32: raise RuntimeError('Configure SECRET_KEY no .env (mínimo 32 caracteres).')
    (ROOT/'data').mkdir(exist_ok=True)
    db.init_app(app); CSRFProtect(app); lm=LoginManager(app)
    @lm.user_loader
    def load(uid): return db.session.get(Owner,int(uid)) if uid.isdigit() else None
    @lm.unauthorized_handler
    def unauthorized(): return jsonify(error='Entre na sua conta.'),401
    @app.errorhandler(CSRFError)
    def csrf_error(e): return jsonify(error='Sessão ou token CSRF inválido. Recarregue.'),400
    @app.errorhandler(ValueError)
    def invalid(e): db.session.rollback(); return jsonify(error=str(e)),400
    @app.errorhandler(413)
    def too_large(e): return jsonify(error='Arquivo muito grande.'),413
    @app.errorhandler(500)
    def fail(e): db.session.rollback(); return jsonify(error='Falha interna. Consulte o servidor.'),500
    @app.after_request
    def headers(r):
        r.headers['Cache-Control']='no-store'; r.headers['X-Content-Type-Options']='nosniff'; r.headers['X-Frame-Options']='DENY'; r.headers['Referrer-Policy']='no-referrer'; return r
    def now(): return datetime.now(ZoneInfo(os.getenv('APP_TIMEZONE','America/Maceio')))
    def body():
        value=request.get_json(silent=True)
        if not isinstance(value,dict): raise ValueError('Envie um objeto JSON.')
        return value
    def text(v,limit=4000):
        if not isinstance(v,str) or not v.strip() or len(v)>limit: raise ValueError('Preencha o campo de texto dentro do limite.')
        return v.strip()
    def day(v):
        try: return date.fromisoformat(v)
        except (ValueError,TypeError): raise ValueError('Data inválida.')
    def rows(kind): return Record.query.filter_by(kind=kind).order_by(Record.id.desc()).all()
    def pack(r): return {'id':r.id,**r.data,'created':r.created}
    def audit(action,resource,details=None): db.session.add(Audit(action=action,resource=resource,details=details or {}))
    def add(kind,data):
        r=Record(kind=kind,data=data); db.session.add(r); db.session.flush(); audit('criar',f'{kind}:{r.id}'); return r
    def find(kind,key,value): return next((r for r in rows(kind) if r.data.get(key)==value),None)
    def schedule(d=None):
        versions=[r.data for r in rows('schedule') if d is None or r.data['vigencia']<=d.isoformat()]
        return versions[0] if versions else DEFAULT.copy()
    def planned(d):
        c=schedule(d); holiday=False
        if c['feriados']:
            from workalendar.america import Brazil
            holiday=d in dict(Brazil().holidays(d.year))
        return planned_minutes(d,c,holiday)
    def month_days():
        try:
            m=request.args.get('mes',now().strftime('%Y-%m')); first=date.fromisoformat(m+'-01')
        except ValueError: raise ValueError('Mês inválido.')
        return [first+timedelta(days=i) for i in range(calendar.monthrange(first.year,first.month)[1])]
    def month_data():
        days=month_days(); shifts={r.data['data']:r for r in rows('shift')}; absences={r.data['data']:r for r in rows('absence')}; output=[]
        for d in days:
            key=d.isoformat(); r=shifts.get(key); p=r.data['previsto'] if r else planned(d); a=absences.get(key)
            result=calculate(r.data['eventos'],p) if r else {'status':'sem registro','trabalhado':None,'saldo':None,'he':None,'previsto':p}
            absence='—'
            if a: absence=a.data['status']
            elif d<now().date() and p>0 and not r and d>=day(next((r.data['data'] for r in rows('start')),now().date().isoformat())): absence='pendente de revisão'
            output.append({'data':key,**result,'falta':absence,'eventos':r.data['eventos'] if r else []})
        return output
    @app.get('/')
    def index(): return send_from_directory(app.static_folder,'index.html')
    @app.get('/api/session')
    def state(): return jsonify(csrf=generate_csrf(),authenticated=current_user.is_authenticated,setup=Owner.query.count()==0)
    @app.post('/api/setup')
    def setup():
        if Owner.query.count(): return jsonify(error='Administrador já cadastrado.'),409
        b=body(); name=text(b.get('nome'),120); email=text(b.get('email'),254).lower(); password=text(b.get('senha'),128)
        if '@' not in email or len(password)<12: raise ValueError('E-mail válido e senha de pelo menos 12 caracteres.')
        owner=Owner(id=1,name=name,email=email,password=generate_password_hash(password)); db.session.add(owner); add('start',{'data':now().date().isoformat()}); audit('cadastro','owner:1'); db.session.commit(); login_user(owner); session.permanent=True; return jsonify(ok=True)
    @app.post('/api/login')
    def login():
        b=body(); email=text(b.get('email'),254).lower(); pwd=text(b.get('senha'),128); owner=Owner.query.filter_by(email=email).first()
        if not owner or not check_password_hash(owner.password,pwd): return jsonify(error='Credenciais inválidas.'),401
        login_user(owner); session.permanent=True; audit('login','owner:1'); db.session.commit(); return jsonify(ok=True)
    @app.post('/api/logout')
    @login_required
    def logout(): logout_user(); session.clear(); return jsonify(ok=True)
    @app.route('/api/profile',methods=['GET','POST'])
    @login_required
    def profile():
        if request.method=='POST':
            b=body(); current_user.name=text(b.get('nome'),120); audit('editar','owner:1'); db.session.commit()
        return jsonify(nome=current_user.name,email=current_user.email,facial=bool(current_user.face_template))
    @app.post('/api/face')
    @login_required
    def face():
        b=body()
        if not check_password_hash(current_user.password,text(b.get('senha'),128)): return jsonify(error='Senha incorreta.'),403
        if b.get('remover') is True: current_user.face_template=None
        elif b.get('consentimento') is True: current_user.face_template=biometria.enroll(b.get('imagem'))
        else: raise ValueError('Confirme o consentimento para cadastrar a biometria.')
        audit('biometria alterada','owner:1'); db.session.commit(); return jsonify(ok=True)
    @app.route('/api/schedule',methods=['GET','POST'])
    @login_required
    def work_schedule():
        if request.method=='GET': return jsonify(schedule())
        b=body(); c={k:b.get(k) for k in DEFAULT}; d=now().date()+timedelta(days=1)
        if not isinstance(c['dias'],list) or not c['dias'] or any(type(x)!=int or x not in range(7) for x in c['dias']) or type(c['intervalo'])!=int or c['intervalo']<0 or type(c['feriados'])!=bool: raise ValueError('Jornada inválida.')
        try: duration=planned_minutes(date(2026,11,30)+timedelta(days=c['dias'][0]),c)
        except (ValueError,TypeError): raise ValueError('Horários inválidos.')
        if not 0<duration<=1440 or c['entrada']==c['saida']: raise ValueError('Duração de jornada inválida.')
        c['vigencia']=d.isoformat(); add('schedule',c); db.session.commit(); return jsonify(c)
    @app.post('/api/punch')
    @login_required
    def punch():
        b=body()
        if not current_user.face_template: raise ValueError('Cadastre sua biometria no perfil.')
        if not biometria.verify(b.get('imagem'),current_user.face_template): return jsonify(error='Verificação facial não confirmada.'),403
        t=now(); key=t.date().isoformat(); r=find('shift','data',key)
        yesterday=(t.date()-timedelta(days=1)).isoformat(); previous=find('shift','data',yesterday)
        if previous and 0<len(previous.data['eventos'])<4 and t-datetime.fromisoformat(previous.data['eventos'][0])<timedelta(hours=24): r=previous; key=yesterday
        events=list(r.data['eventos']) if r else []
        if len(events)>=4 or b.get('evento')!=EVENTOS[len(events)]: raise ValueError('Evento fora da sequência da jornada.')
        if events and t<=datetime.fromisoformat(events[-1]): raise ValueError('Horário inválido.')
        events.append(t.isoformat()); data={'data':key,'eventos':events,'previsto':r.data['previsto'] if r else planned(t.date())}
        if r: r.data=data; audit('ponto',f'shift:{r.id}',{'evento':b['evento']})
        else: r=add('shift',data)
        db.session.commit(); return jsonify(**pack(r),**calculate(events,data['previsto']))
    @app.post('/api/correction')
    @login_required
    def correction():
        b=body(); key=day(b.get('data')).isoformat(); r=find('shift','data',key)
        if not r or not check_password_hash(current_user.password,text(b.get('senha'),128)): raise ValueError('Registro inexistente ou senha incorreta.')
        ev=b.get('eventos'); reason=text(b.get('motivo'),500)
        if not isinstance(ev,list) or any(not isinstance(x,str) for x in ev) or calculate(ev,r.data['previsto'])['status']!='valido': raise ValueError('Informe quatro horários ISO com fuso, em ordem.')
        timestamps=[datetime.fromisoformat(x) for x in ev]
        if timestamps[0].astimezone(now().tzinfo).date().isoformat()!=key or timestamps[-1]>now(): raise ValueError('Data ou horário incompatível.')
        audit('corrigir ponto',f'shift:{r.id}',{'anterior':r.data,'motivo':reason}); r.data={**r.data,'eventos':ev,'corrigido':True}; db.session.commit(); return jsonify(ok=True)
    @app.get('/api/jornada')
    @login_required
    def journey(): return jsonify(month_data())
    @app.post('/api/absence')
    @login_required
    def absence():
        b=body(); d=day(b.get('data')); key=d.isoformat(); status=b.get('status')
        if d>=now().date() or planned(d)<=0 or find('shift','data',key) or status not in ('justificada','injustificada','dispensada'): raise ValueError('Somente dias previstos, passados e sem ponto podem ser classificados.')
        data={'data':key,'status':status,'motivo':text(b.get('motivo'),500)}; r=find('absence','data',key)
        if r: audit('reclassificar',f'absence:{r.id}',{'anterior':r.data}); r.data=data
        else: add('absence',data)
        db.session.commit(); return jsonify(ok=True)
    @app.route('/api/finance',methods=['GET','POST'])
    @login_required
    def finance():
        if request.method=='POST':
            b=body(); kind=b.get('tipo'); status=b.get('status')
            if kind not in ('receita','despesa') or status not in ('realizado','pendente'): raise ValueError('Tipo ou status inválido.')
            add('finance',{'tipo':kind,'status':status,'centavos':money_cents(b.get('valor')),'data':day(b.get('data')).isoformat(),'descricao':text(b.get('descricao'),250)}); db.session.commit()
        return jsonify([pack(r) for r in rows('finance')])
    @app.route('/api/requests',methods=['GET','POST'])
    @login_required
    def demands():
        if request.method=='GET': return jsonify([pack(r) for r in rows('request')])
        b=body(); agents=b.get('agents'); provider=b.get('provider','openai'); brief=text(b.get('brief'),12000); title=text(b.get('title'),150)
        if not isinstance(agents,list) or not 1<=len(agents)<=3 or any(a not in integracoes.AGENTES for a in agents) or len(set(agents))!=len(agents): raise ValueError('Selecione de um a três agentes distintos.')
        if provider!='openai': raise ValueError('Apenas OpenAI é suportada nesta versão.')
        if b.get('consent') is not True: raise ValueError('Autorize o envio do brief à OpenAI.')
        data={'title':title,'brief':brief,'agents':agents,'provider':provider,'status':'aguardando revisão','output':''}
        try: data['output']='\n\n'.join(integracoes.generate(a,brief) for a in agents)+'\n\nCOORDENAÇÃO: revisar conflitos, premissas e dependências. Nenhuma ação externa executada.'
        except ValueError: raise
        except Exception: data['status']='falha'; data['output']='OpenAI indisponível, limite atingido ou configuração inválida.'
        r=add('request',data); db.session.commit(); return jsonify(pack(r))
    @app.post('/api/requests/<int:rid>/review')
    @login_required
    def review(rid):
        r=db.session.get(Record,rid); b=body(); decision=b.get('decision')
        if not r or r.kind!='request' or r.data['status']!='aguardando revisão' or decision not in ('aprovado','rejeitado','ajustes solicitados'): raise ValueError('Revisão inválida.')
        r.data={**r.data,'status':decision,'justificativa':text(b.get('reason'),500)}; audit('revisar',f'request:{rid}',{'decisao':decision}); db.session.commit(); return jsonify(ok=True)
    @app.post('/api/pdf')
    @login_required
    def pdf():
        from pypdf import PdfReader
        f=request.files.get('arquivo')
        if not f: raise ValueError('Selecione um PDF.')
        try:
            reader=PdfReader(f.stream); content='\n'.join(p.extract_text() or '' for p in reader.pages[:20])[:10000]
        except Exception: raise ValueError('PDF inválido, protegido ou não suportado.')
        return jsonify(texto=content)
    @app.get('/api/clock')
    @login_required
    def clock(): return jsonify(integracoes.check_clock(os.getenv('APP_TIMEZONE','America/Maceio')))
    def dashboard_data():
        days=month_data(); keys={d['data'] for d in days}; finance=[r.data for r in rows('finance') if r.data['data'] in keys and r.data['status']=='realizado']; demands=[r.data for r in rows('request') if r.created[:7]==days[0]['data'][:7]]
        accumulated=sum(calculate(r.data['eventos'],r.data['previsto'])['saldo'] or 0 for r in rows('shift') if r.data['data']<=days[-1]['data'])
        return {'acumulado':accumulated,'dias':days,'receitas':sum(r['centavos'] for r in finance if r['tipo']=='receita'),'despesas':sum(r['centavos'] for r in finance if r['tipo']=='despesa'),'saldo':sum(d['saldo'] or 0 for d in days),'he':sum(d['he'] or 0 for d in days),'faltas':sum(d['falta']=='injustificada' for d in days),'pendencias':sum(d['falta']=='pendente de revisão' for d in days),'agentes':{a:sum(a in r['agents'] for r in demands) for a in integracoes.AGENTES},'revisoes':sum(r['status']=='aguardando revisão' for r in demands)}
    @app.get('/api/dashboard')
    @login_required
    def dashboard(): return jsonify(dashboard_data())
    @app.get('/api/chart/<kind>')
    @login_required
    def chart(kind):
        from matplotlib.figure import Figure
        import pandas as pd
        d=dashboard_data(); fig=Figure(figsize=(7,3),layout='constrained'); ax=fig.subplots(); frame=pd.DataFrame(d['dias'])
        if kind=='finance': ax.bar(['Receitas','Despesas'],[d['receitas']/100,d['despesas']/100],color=['#10b981','#f97316']); ax.set_ylabel('R$')
        elif kind=='jornada': ax.plot(frame['data'].str[-2:],frame['trabalhado'].astype(float)/60,marker='.',label='Trabalhado'); ax.plot(frame['data'].str[-2:],frame['previsto']/60,label='Previsto'); ax.legend(); ax.set_ylabel('Horas'); ax.tick_params(axis='x',labelsize=6)
        elif kind=='he': ax.bar(frame['data'].str[-2:],pd.to_numeric(frame['he'],errors='coerce')/60); ax.set_ylabel('Horas extras'); ax.tick_params(axis='x',labelsize=6)
        elif kind=='faltas': ax.bar(['Injustificadas','Justificadas','Pendentes'],[d['faltas'],sum(x['falta']=='justificada' for x in d['dias']),d['pendencias']]); ax.set_ylabel('Dias')
        elif kind=='agentes': ax.barh(list(d['agentes']),list(d['agentes'].values())); ax.set_xlabel('Demandas')
        else: raise ValueError('Gráfico inválido.')
        out=io.BytesIO(); fig.savefig(out,format='png',dpi=125); return Response(out.getvalue(),mimetype='image/png')
    @app.get('/api/export')
    @login_required
    def export():
        out=io.StringIO(); writer=csv.writer(out,delimiter=';'); writer.writerow(['data','previsto_min','trabalhado_min','saldo_min','he_min','status','falta']); writer.writerows([[r[k] for k in ('data','previsto','trabalhado','saldo','he','status','falta')] for r in month_data()]); return Response('\ufeff'+out.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=jornada.csv'})
    @app.get('/api/audit')
    @login_required
    def history(): return jsonify([{'acao':r.action,'recurso':r.resource,'data':r.created,'detalhes':r.details} for r in Audit.query.order_by(Audit.id.desc()).limit(100)])
    with app.app_context(): db.create_all()
    return app
