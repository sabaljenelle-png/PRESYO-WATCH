import os
from dotenv import load_dotenv
from waitress import serve
load_dotenv()
from observatory.app import create_app
app=create_app()
if __name__=='__main__':
    host=os.getenv('HOST','127.0.0.1');port=int(os.getenv('PORT','5101'))
    if host not in ('127.0.0.1','localhost','::1') and (not os.getenv('SECRET_KEY') or os.getenv('COOKIE_SECURE')!='1'):
        raise SystemExit('Shared hosting requires SECRET_KEY and HTTPS secure cookies. Deployment is not configured.')
    print(f'PresyoWatch · http://{host}:{port}',flush=True);serve(app,host=host,port=port,threads=6)
