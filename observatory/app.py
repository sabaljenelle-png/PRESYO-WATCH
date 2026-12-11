import csv
import hashlib
import json
import io
import os
import re
import secrets
from pathlib import Path
from functools import wraps
from datetime import datetime,timezone
from flask import Flask,render_template,request,jsonify,g,session,redirect,url_for,send_from_directory,Response
from werkzeug.middleware.proxy_fix import ProxyFix
from .repository import Repository,ConflictError
from .domain import ValidationError,PriceObservation,money_cents,text,week_start,summarize,trend
from .charts import trend_svg
from .exchange import exchange_rate
from pipeline.run import run_pipeline


def create_app(config=None):
    root=Path(__file__).resolve().parents[1]
    app=Flask(__name__,template_folder=str(root/'templates'),static_folder=str(root/'static'))
    app.config.update(DATABASE_FILE=os.getenv('DATABASE_FILE',str(root/'data/prices.sqlite')),SECRET_KEY=os.getenv('SECRET_KEY'),SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE')=='1',MAX_CONTENT_LENGTH=512000,SEED=True,TESTING=False)
    if config:app.config.update(config)
    database_url=app.config.get('DATABASE_URL',os.getenv('DATABASE_URL',''))
    if config and 'DATABASE_FILE' in config and 'DATABASE_URL' not in config:database_url=''
    production=os.getenv('APP_ENV')=='production'
    if production:
        if not database_url:raise ValueError('Production requires DATABASE_URL; Render cannot persist local SQLite.')
        if not app.config['SECRET_KEY'] or len(app.config['SECRET_KEY'])<32:raise ValueError('SECRET_KEY must contain at least 32 characters.')
        if not app.config['SESSION_COOKIE_SECURE'] or os.getenv('TRUST_PROXY')!='1':raise ValueError('Set COOKIE_SECURE=1 and TRUST_PROXY=1 behind Render HTTPS.')
    if os.getenv('TRUST_PROXY')=='1':app.wsgi_app=ProxyFix(app.wsgi_app,x_for=1,x_proto=1)
    if not app.config['SECRET_KEY']:
        keyfile=Path(app.config['DATABASE_FILE']).parent/'session.key';keyfile.parent.mkdir(parents=True,exist_ok=True)
        if not keyfile.exists():keyfile.write_text(secrets.token_hex(32))
        app.config['SECRET_KEY']=keyfile.read_text()
    if database_url:
        from .postgres import PostgresRepository
        repo=PostgresRepository(database_url,app.config.get('PGSSLROOTCERT',os.getenv('PGSSLROOTCERT')),schema=app.config.get('DATABASE_SCHEMA','presyowatch'))
    else:repo=Repository(app.config['DATABASE_FILE'],seed=app.config['SEED'])
    app.extensions['repository']=repo
    def api_request():return request.path.startswith('/api/')
    @app.before_request
    def prepare():
        g.user=repo.user(session.get('uid')) if session.get('uid') else None
        session.setdefault('csrf',secrets.token_hex(24))
        if request.method in ('POST','PUT','PATCH','DELETE') and not secrets.compare_digest(session['csrf'],request.headers.get('X-CSRF-Token',request.form.get('csrf',''))):raise ValidationError('Refresh the page before submitting (CSRF token missing).')
    @app.after_request
    def headers(response):
        response.headers.update({'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'same-origin','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; form-action 'self'; frame-ancestors 'none'"})
        if request.endpoint!='static':response.headers['Cache-Control']='no-store'
        return response
    def protected(roles=None):
        def decorate(view):
            @wraps(view)
            def wrapper(*args,**kwargs):
                if not g.user:
                    if api_request():return {'error':'Please sign in.'},401
                    return redirect(url_for('login'))
                if roles and g.user['role'] not in roles:raise PermissionError('This action is not available for your role.')
                return view(*args,**kwargs)
            return wrapper
        return decorate
    def body():
        data=request.get_json()
        if not isinstance(data,dict):raise ValidationError('Supply a JSON object.')
        return data
    def selected_week():return week_start(request.args.get('week') or None)
    @app.context_processor
    def common():return {'user':g.user,'csrf':session['csrf'],'current_week':week_start(),'nav':request.endpoint}
    @app.template_filter('peso')
    def peso(value):return f'₱{float(value):,.2f}'
    @app.route('/login',methods=['GET','POST'])
    def login():
        error=None
        if request.method=='POST':
            try:
                email=text(request.form.get('email'),'Email',254).casefold();password=text(request.form.get('password'),'Password',256)
                if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise ValidationError('Enter a valid email.')
                if request.form.get('action')=='register':
                    if len(password)<8:raise ValidationError('Use at least eight password characters.')
                    user=repo.register(text(request.form.get('name'),'Name',100),email,password)
                else:
                    user=repo.login(email,password)
                    if not user:raise ValidationError('Email or password is incorrect.')
                session.clear();session['uid']=user['id'];session['csrf']=secrets.token_hex(24)
                return redirect(url_for('board' if user['role']=='consumer' else 'workspace'))
            except ValidationError as problem:error=str(problem)
        return render_template('login.html',error=error),400 if error else 200
    @app.post('/logout')
    def logout():session.clear();return redirect(url_for('board'))
    @app.get('/')
    def board():
        week=selected_week();records=repo.prices();summary=summarize(records,week);commodities=repo.all('select * from commodities order by name');selected=request.args.get('commodity') or (commodities[0]['id'] if commodities else '')
        commodity=next((c for c in commodities if c['id']==selected),None)
        if not commodity:raise ValidationError('Choose an existing commodity.')
        points=trend(records,selected)
        comparison=[r for r in records if r['week']==week and r['commodity_id']==selected]
        return render_template('board.html',week=week,summary=summary,commodities=commodities,selected=commodity,chart=trend_svg(points,commodity['unit']),points=points,comparison=sorted(comparison,key=lambda r:r['price_cents']),alerts=[a for a in repo.alerts() if a['week']==week][:8])
    @app.get('/workspace')
    @protected(('monitor','market_admin'))
    def workspace():return render_template('workspace.html',markets=repo.all('select * from markets order by name'),commodities=repo.all('select * from commodities order by name'))
    @app.get('/pipeline')
    @protected(('monitor','market_admin'))
    def pipeline_page():return render_template('pipeline.html')
    @app.get('/api/session')
    def api_session():return {'user':g.user,'csrf':session['csrf']}
    @app.get('/api/catalog')
    def api_catalog():return {'markets':repo.all('select * from markets order by name'),'commodities':repo.all('select * from commodities order by name')}
    @app.get('/api/live-version')
    def live_version():
        # Hash only records the caller may read. Public boards never track drafts.
        public=request.args.get('scope')=='public'
        viewer=None if public else g.user
        state={'prices':repo.prices(viewer),'catalog':api_catalog()}
        if not public and viewer and viewer['role'] in ('monitor','market_admin'):
            state['runs']=repo.runs(viewer)
        encoded=json.dumps(state,sort_keys=True,separators=(',',':')).encode()
        return {'version':hashlib.sha256(encoded).hexdigest(),'user_id':g.user['id'] if g.user else None}
    @app.get('/api/prices')
    def api_prices():
        rows=repo.prices(g.user)
        weeks=sorted({r['week'] for r in rows},reverse=True)
        if request.args.get('run'):
            if not g.user:raise PermissionError('Sign in to view imported observations.')
            imported=repo.run(request.args['run'],g.user)
            ids=set(imported.get('summary',{}).get('imported_ids',[]))
            rows=[r for r in rows if r['id'] in ids]
        for key in ('market_id','commodity_id','week','status'):
            if request.args.get(key):rows=[r for r in rows if r[key]==request.args[key]]
        query=request.args.get('q','').strip().casefold()
        if len(query)>100:raise ValidationError('Search must be at most 100 characters.')
        if query:rows=[r for r in rows if query in r['commodity_name'].casefold()]
        try:limit=int(request.args.get('limit',50));offset=int(request.args.get('offset',0))
        except ValueError:raise ValidationError('Pagination must use whole numbers.')
        if not 1<=limit<=250 or not 0<=offset<=100000:raise ValidationError('Use a limit of 1–250 and a nonnegative offset.')
        return {'items':rows[offset:offset+limit],'total':len(rows),'limit':limit,'offset':offset,'weeks':weeks}
    @app.get('/api/prices/<identity>')
    @protected()
    def api_price(identity):
        row=next((p for p in repo.prices(g.user) if p['id']==identity),None)
        if not row:raise LookupError('Observation not found.')
        return row
    @app.post('/api/prices')
    @protected(('monitor','market_admin'))
    def api_price_add():return jsonify(repo.insert_prices([PriceObservation.validate(body(),repo,g.user)],g.user)[0]),201
    @app.put('/api/prices/<identity>')
    @protected(('monitor','market_admin'))
    def api_price_edit(identity):return repo.edit(identity,body(),g.user)
    @app.delete('/api/prices/<identity>')
    @protected(('monitor','market_admin'))
    def api_price_delete(identity):repo.remove(identity,g.user);return '',204
    @app.post('/api/prices/<identity>/publish')
    @protected(('monitor',))
    def api_publish(identity):return repo.publish(identity,g.user)
    @app.post('/api/prices/<identity>/retract')
    @protected(('monitor',))
    def api_retract(identity):return repo.publish(identity,g.user,True)
    @app.get('/api/summary')
    def api_summary():return jsonify(summarize(repo.prices(),selected_week()))
    @app.get('/api/trends/<identity>')
    def api_trend(identity):
        if not repo.one('select id from commodities where id=?',(identity,)):raise LookupError('Commodity not found.')
        return jsonify(trend(repo.prices(),identity))
    @app.get('/api/alerts')
    def api_alerts():return jsonify(repo.alerts()[:250])
    @app.get('/api/exchange')
    def api_exchange():return exchange_rate(request.args.get('currency','USD'))
    @app.put('/api/commodities/<identity>')
    @protected(('monitor',))
    def api_ceiling(identity):
        data=body();ceiling=money_cents(data.get('ceiling'))
        try:threshold=float(data.get('alert_pct'))
        except (TypeError,ValueError):raise ValidationError('Alert threshold must be 1–100 percent.')
        if not 1<=threshold<=100:raise ValidationError('Alert threshold must be 1–100 percent.')
        with repo.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('select id from commodities where id=?',(identity,)).fetchone():raise LookupError('Commodity not found.')
            db.execute('update commodities set ceiling_cents=?,alert_pct=? where id=?',(ceiling,threshold,identity));repo.audit(db,g.user,'commodity_reference_changed',identity);repo.rebuild_alerts(db)
        return repo.one('select * from commodities where id=?',(identity,))
    @app.post('/api/pipeline/import')
    @protected(('monitor','market_admin'))
    def api_pipeline_import():
        report=run_pipeline(body().get('rows'),repo,g.user)
        return jsonify(report),201 if report['status']=='done' else 400
    @app.get('/api/pipeline/runs')
    @protected(('monitor','market_admin'))
    def api_pipeline_runs():return jsonify(repo.runs(g.user))
    @app.get('/export.csv')
    def export_csv():
        stream=io.StringIO();writer=csv.writer(stream);writer.writerow(['market','commodity','unit','week','price_php','status'])
        for row in repo.prices(g.user):writer.writerow([("'"+str(v)) if str(v).startswith(('=','+','-','@')) else v for v in [row['market_name'],row['commodity_name'],row['unit'],row['week'],f"{row['price_cents']/100:.2f}",row['status']]])
        return Response('\ufeff'+stream.getvalue(),mimetype='text/csv',headers={'Content-Disposition':'attachment; filename=presyowatch-prices.csv'})
    @app.get('/architecture')
    def architecture():return send_from_directory(root/'docs','architecture.html')
    @app.get('/compare')
    def compare():return send_from_directory(root/'docs','compare.html')
    @app.get('/presentation')
    def presentation():return send_from_directory(root/'docs','presentation.html')
    @app.get('/evidence/<path:name>')
    def evidence(name):return send_from_directory(root/'docs/evidence',name)
    @app.get('/api/health')
    def health():repo.one('select 1 as ok');return {'status':'ok'}
    @app.errorhandler(ValidationError)
    def invalid(error):return ({'error':str(error)},409 if isinstance(error,ConflictError) else 400) if api_request() else (render_template('error.html',message=str(error)),400)
    @app.errorhandler(PermissionError)
    def denied(error):return ({'error':str(error)},403) if api_request() else (render_template('error.html',message=str(error)),403)
    @app.errorhandler(LookupError)
    def missing(error):return ({'error':str(error)},404) if api_request() else (render_template('error.html',message=str(error)),404)
    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(413)
    @app.errorhandler(415)
    @app.errorhandler(500)
    def http_error(error):return ({'error':'The request could not be completed.' if error.code==500 else error.description},error.code) if api_request() else (render_template('error.html',message='The page or request could not be completed.'),error.code)
    return app
