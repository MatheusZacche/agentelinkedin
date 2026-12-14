import sys, pathlib, json
from playwright.sync_api import sync_playwright
src = pathlib.Path(r"C:/Users/Notebook/Desktop/Projetos/painel-inbound-gobeaute/index.html").as_uri()
dst = sys.argv[1]
fake = {
 "solicitadas_abertas":5,"solicitadas_hoje":2,"aguardando_coleta":18,"emitida_hoje":3,"em_transito":23,"coletada_hoje":7,
 "entregue_7d":41,"entregue_hoje":9,
 "nos_cds_agora_det":[{"transportadora":"Transportadora B","cd":"CD Leste","chegada":"07:40","minutos":32}],
 "parada_sem_coleta_3du":4,"parada_em_transito_3du":2,"coletada_sem_previsao":3,"ressalva_7d":1,"nf_cancelada":2,
 "nfs_com_ocorrencia_aberta":1,"ocorrencias_abertas":[{}],
 "solicitacoes_abertas":[
   {"local":"FORNECEDOR A EMBALAGENS LTDA","data":"07/01","volume":"12 volumes","status":"agendada"},
   {"local":"FORNECEDOR B COSMÉTICOS LTDA","data":"07/01","volume":"30 volumes","status":"agendada"},
   {"local":"FORNECEDOR C INDÚSTRIA LTDA","data":"08/01","volume":"8 volumes","status":"aberta"}],
 "previsto_chegar":[{"cd":"CD Leste","hoje":5,"amanha":0},{"cd":"CD Norte","hoje":4,"amanha":0},{"cd":"CD Sul","hoje":3,"amanha":0},{"cd":"CD Oeste","hoje":0,"amanha":6}],
 "atividade":[]
}
zico = ["Cobrar as <b>4 NFs</b> paradas há mais de 3 dias úteis sem coleta, <b>3</b> delas com a Transportadora A.",
        "Confirmar as <b>12 chegadas</b> previstas para hoje, com destaque para o CD Leste (<b>5</b>).",
        "Pedir previsão das <b>3 NFs</b> coletadas que ainda estão sem data de entrega."]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    ctx = b.new_context(viewport={"width":1688,"height":893}, device_scale_factor=1.5)
    ctx.route("**/*supabase*/**", lambda r: r.abort())
    ctx.route("**/rest/v1/**", lambda r: r.abort())
    pg = ctx.new_page()
    pg.on("dialog", lambda d: d.dismiss())
    pg.goto(src); pg.wait_for_timeout(2000)
    now = "Date.now()"
    pg.evaluate("""([fake, zico]) => {
      window.isAdmin=()=>true; window.isTransportadora=()=>false;
      const ago=m=>new Date(Date.now()-m*60000).toISOString();
      fake.atividade=[
        {tipo:'checkin',txt:'Transportadora A saiu do CD Sul (3 NFs)',em:ago(25)},
        {tipo:'chegada',txt:'Transportadora B chegou no CD Leste',em:ago(32)},
        {tipo:'coleta',txt:'matheus.caetano pediu coleta em FORNECEDOR A EMBALAGENS LTDA',em:ago(90)},
        {tipo:'coleta',txt:'Coleta agendada em FORNECEDOR B COSMÉTICOS LTDA',em:ago(150)}];
      document.getElementById('login-screen').style.display='none';
      const app=document.getElementById('app-screen'); app.style.display='block';
      document.querySelectorAll('.main').forEach(m=>m.style.display='none');
      document.getElementById('aba-inicio').style.display='block';
      document.getElementById('sb-nome').textContent='Matheus Zacche';
      document.getElementById('sb-perfil').textContent='Gestão';
      document.getElementById('sb-av').textContent='MZ';
      document.getElementById('sb-ger').style.display=''; document.getElementById('sb-receb').style.display='';
      document.querySelectorAll('.sb-nav a').forEach(x=>x.classList.toggle('on',x.id==='sb-inicio'));
      const t=document.getElementById('tb-tit'); if(t) t.textContent='Início';
      document.getElementById('ini-ola').textContent='Bom dia, Matheus';
      document.getElementById('ini-data').textContent='quinta-feira, 07/01 · atualizado às 08:12';
      iniRender(fake);
      const z=document.getElementById('zico-resumo'); z.style.display='';
      z.querySelector('ul').innerHTML=zico.map(x=>'<li>'+x+'</li>').join('');
      const s=document.createElement('div');s.textContent='dados fictícios';s.style.cssText='position:fixed;right:22px;bottom:14px;font:500 11px Poppins,sans-serif;color:#6E6E6E;background:#fff;border:1px solid #e3e8ef;border-radius:999px;padding:3px 10px;z-index:99999';document.body.appendChild(s);
    }""", [fake, zico])
    pg.wait_for_timeout(800)
    pg.screenshot(path=dst)
    b.close()
print("ok")
