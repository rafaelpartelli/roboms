import json, os, sys, subprocess, tempfile, importlib.util, ftplib, io
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ok=0
def mod(path,name):
    s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
# ---- conferir.py
C=mod(f'{R}/robo_tce_es/conferir.py','conferir')
def D(ano,mes,apl,hab): return {"meta":{"anoRef":ano,"mesMax":mes},"es":{"aplicacao":apl,"valorHab":hab}}
def roda(n,a):
    try: C.conferir(n,a); return 'ok'
    except SystemExit as e: return 'bloq'
casos=[("mesmo período, +10%",D(2026,10,110,11),D(2026,10,100,10),'ok'),
       ("mesmo período, +60%",D(2026,10,160,10),D(2026,10,100,10),'bloq'),
       ("mesmo período, zerado",D(2026,10,0,10),D(2026,10,100,10),'bloq'),
       ("virada do ano jan/27 x dez/26 (-92%)",D(2027,1,8,1),D(2026,12,100,10),'ok'),
       ("fev x jan (+100%)",D(2027,2,16,2),D(2027,1,8,1),'ok'),
       ("período anterior ao publicado",D(2026,9,100,10),D(2026,10,100,10),'bloq'),
       ("publicado schema antigo, +10%",D(2026,10,110,11),{"total":{"aplicado":100,"valorMedioHabitante":10}},'ok'),
       ("publicado schema antigo, -70%",D(2026,10,30,10),{"total":{"aplicado":100,"valorMedioHabitante":10}},'bloq'),
       ("sem publicado",D(2026,10,100,10),{},'ok')]
for nome,n,a,esp in casos:
    r=roda(n,a); assert r==esp,(nome,r); ok+=1; print('OK conferir:',nome,'->',r)
# ---- enviar.py com FTP falso
class FakeFTP:
    files={}; fail_store=False; tls_fail=False; plain_used=False
    def __init__(s,*a,**k):
        if FakeFTP.tls_fail: raise OSError('TLS handshake falhou')
    def login(s,*a): pass
    def prot_p(s): pass
    def cwd(s,p): pass
    def nlst(s): return list(FakeFTP.files)
    def delete(s,n):
        if n not in FakeFTP.files: raise ftplib.error_perm('550 nao existe')
        FakeFTP.files.pop(n)
    def rename(s,a,b): FakeFTP.files[b]=FakeFTP.files.pop(a)
    def size(s,n): return len(FakeFTP.files[n])
    def storbinary(s,cmd,f):
        n=cmd.split(' ',1)[1]; data=f.read()
        if FakeFTP.fail_store: FakeFTP.files[n]=data[:5]; raise OSError('conexão caiu')
        FakeFTP.files[n]=data
    def quit(s): pass
class Plain:
    def __init__(s,*a,**k): FakeFTP.plain_used=True
for robo,arq in [('robo','dados-mg.json'),('robo_tce_es','dados.json')]:
    E=mod(f'{R}/{robo}/enviar.py','env_'+robo)
    E.ftplib.FTP_TLS=FakeFTP; E.ftplib.FTP=Plain
    E.ler_env=lambda: {'FTP_HOST':'h','FTP_USUARIO':'u','FTP_SENHA':'s'}
    E.PAGINA_DIR=__import__('pathlib').Path('/nao/existe') if hasattr(E,'PAGINA_DIR') else None
    tmp=tempfile.mkdtemp(); local=os.path.join(tmp,arq); open(local,'wb').write(b'{"novo":1234567890}')
    # 1) TLS indisponível: aborta sem FTP comum
    FakeFTP.tls_fail=True; FakeFTP.plain_used=False
    try: E.enviar(local); raise AssertionError('devia abortar')
    except SystemExit: pass
    assert not FakeFTP.plain_used; ok+=1; print(f'OK {robo}: sem TLS aborta e não usa FTP comum')
    FakeFTP.tls_fail=False
    # 2) queda no meio do envio: publicado intacto
    FakeFTP.files={arq:b'VELHO'}; FakeFTP.fail_store=True
    try: E.enviar(local)
    except (OSError,SystemExit): pass
    assert FakeFTP.files[arq]==b'VELHO'; ok+=1; print(f'OK {robo}: falha no envio mantém o publicado')
    # 3) sucesso: novo publicado, anterior guardado
    FakeFTP.files={arq:b'VELHO'}; FakeFTP.fail_store=False
    E.enviar(local)
    base=arq[:-5]
    assert FakeFTP.files[arq]==b'{"novo":1234567890}' and FakeFTP.files[base+'_anterior.json']==b'VELHO' and base+'_novo.json' not in FakeFTP.files
    ok+=1; print(f'OK {robo}: sucesso publica novo e guarda _anterior')
# ---- DOU: mescla com RADAR_BASE
sys.path.insert(0,f'{R}/robo_dou')
try:
    Dm=mod(f'{R}/robo_dou/robo_dou.py','dou')
except ModuleNotFoundError:
    import types; sys.modules['requests']=types.ModuleType('requests'); Dm=mod(f'{R}/robo_dou/robo_dou.py','dou')
tmp=tempfile.mkdtemp(); base=os.path.join(tmp,'radar_publicado.json')
antigos=[{"data":"2026-11-2%d"%i,"tipo":"Portaria","numero":"","orgao":"MS","tema":"Outros","titulo":"P%d"%i,"resumo":"r","url":"https://x/%d"%i} for i in range(5)]
json.dump({"atualizado":"2026-11-25","portarias":antigos,"nacional":[{"a":1}],"es":[{"b":2}]},open(base,'w'))
os.environ['RADAR_BASE']=base
dest=os.path.join(tmp,'saida','radar.json')
# dia sem portaria (fim de semana)
Dm.atualizar_radar([],destino=dest); d=json.load(open(dest))
assert len(d['portarias'])==5 and d['nacional']==[{"a":1}] and d['es']==[{"b":2}]; ok+=1
print('OK dou: dia sem portaria mantém histórico (5) e seções nacional/es')
os.remove(dest)
novo={"data":"26/11/2026","secao":"DO1","tipo":"Portaria","orgao":"Ministério da Saúde","titulo":"PORTARIA Nº 1","ementa":"Habilita","link":"http://in.gov.br/1"}
Dm.atualizar_radar([novo],destino=dest); d=json.load(open(dest))
assert len(d['portarias'])==6 and d['portarias'][0]['titulo']=='Portaria Nº 1' and d['es']; ok+=1
print('OK dou: portaria nova entra no topo, histórico preservado (6)')
print('TOTAL OK:',ok)
