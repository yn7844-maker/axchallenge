const app = document.querySelector('#app');
const dialog = document.querySelector('#dialog');
const toast = document.querySelector('#notice');
const routes = [
  ['dashboard','대시보드','grid'], ['projects','출품작 관리','folder'],
  ['judges','심사위원 관리','users'], ['criteria','평가 기준 관리','list'],
  ['results','심사 결과','chart'], ['settings','환경 설정','settings'],
];
const paths = {
  mark:'M13 2 4 14h7l-1 8 10-12h-7l1-8z',
  grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  folder:'M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M22 21v-2a4 4 0 0 0-3-4 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M17 3a4 4 0 0 1 0 8',
  list:'M9 6h11 M9 12h11 M9 18h11 M4 6h1 M4 12h1 M4 18h1',
  chart:'M3 4v16h18 M8 15v-3 M13 15V8 M18 15V5',
  settings:'M12 8v1 M12 15v1 M4 7h16 M4 12h16 M4 17h16 M7 5v4 M16 10v4 M9 15v4',
  exit:'M11 4H5v16h6 M10 12h12 M18 8l4 4-4 4',
  check:'m5 12 4 4L19 6',
  clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z M12 6v6l4 2',
  download:'M12 3v12 M7 10l5 5 5-5 M4 17v4h16v-4',
  refresh:'M20 11a8 8 0 1 0-2 6 M20 4v7h-7',
  plus:'M12 5v14 M5 12h14',
  message:'M20 11a8 8 0 0 1-8 8H4l2-4a8 8 0 1 1 14-4z',
  external:'M13 4h7v7 M20 4l-9 9 M17 13v7H4V7h7',
  close:'m6 6 12 12 M18 6 6 18',
};
const phaseText = {draft:'준비 중',scheduled:'오픈 예정',open:'심사 진행 중',closed:'심사 마감'};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const brand = () => `<a class="brand" href="/"><span class="brand-mark">${icon('mark')}</span> AX CHALLENGE</a>`;
const pill = (label, color='') => `<span class="pill ${color}">${esc(label)}</span>`;
const fmt = (value, digits=0) => value == null ? '—' : Number(value).toLocaleString('ko-KR',{minimumFractionDigits:digits,maximumFractionDigits:digits});
const timeFormat = new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul', dateStyle:'medium', timeStyle:'short'});
const date = value => value ? timeFormat.format(new Date(value)) : '—';
const percent = (a,b) => b ? Math.round(a/b*100) : 0;
const head = (title,desc,actions='') => `<div class="pagehead"><div><h1>${esc(title)}</h1><p class="muted">${esc(desc)}</p></div><div class="actions">${actions}</div></div>`;
const action = (text, id, theme='', glyph='') => `<button class="button ${theme}" id="${id}" type="button">${glyph ? icon(glyph) : ''}${text}</button>`;
const emptyRow = (length, msg) => `<tr><td colspan="${length}" class="empty">${esc(msg)}</td></tr>`;
const fieldInput = (label, name, value='', extra='') => `<label>${esc(label)}<input name="${name}" value="${esc(value)}" ${extra}></label>`;
const select = (options, value) => options.map(([id,name]) => `<option value="${esc(id)}" ${id===value?'selected':''}>${esc(name)}</option>`).join('');
const table = (headers, body) => `<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${body || emptyRow(headers.length,'표시할 데이터가 없습니다.')}</tbody></table></div>`;
let toastTimer;
function notify(message, error=false) {
  clearTimeout(toastTimer);
  toast.className = 'notice'+(error?' error':'');
  toast.textContent = message;
  toastTimer = setTimeout(()=>{toast.textContent='';}, 6500);
}
async function api(path, method='GET', data) {
  const options = {method};
  if (data !== undefined) {
    const file = data instanceof File;
    options.body = file ? data : JSON.stringify(data);
    options.headers = {'Content-Type':file ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'application/json'};
  }
  const res = await fetch(path,options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || '요청을 처리할 수 없습니다.');
  return body;
}
function bind(id,event,callback) {
  document.getElementById(id)?.addEventListener(event,callback);
}
async function operation(task) {
  try { return await task(); }
  catch (error) { notify(error.message,true); return null; }
}
function modal(title, contents, submitLabel, onSubmit) {
  dialog.innerHTML = `<div class="dialog-head"><h2 id="dialog-title">${esc(title)}</h2><button id="close-dialog" class="button icon-only plain" aria-label="닫기">${icon('close')}</button></div>
  <form id="modal-form" class="dialog-body">${contents}<div id="modal-error" class="notice error" role="alert"></div>
  <div class="dialog-foot"><button type="button" id="cancel-dialog" class="button">${submitLabel?'돌아가기':'닫기'}</button>
  ${submitLabel?`<button type="submit" class="button primary">${esc(submitLabel)}</button>`:''}</div></form>`;
  bind('close-dialog','click',()=>dialog.close());
  bind('cancel-dialog','click',()=>dialog.close());
  bind('modal-form','submit',async event=>{
    event.preventDefault();
    if (!onSubmit) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    form.querySelector('button[type=submit]').disabled = true;
    document.querySelector('#modal-error').textContent = '';
    try {
      const after = await onSubmit(data);
      dialog.close();
      if (typeof after === 'function') after();
    } catch (error) {
      document.querySelector('#modal-error').textContent = error.message;
      form.querySelector('button[type=submit]').disabled = false;
    }
  });
  if (!dialog.open) dialog.showModal();
}
let user;
function hookLogout() {
  document.querySelectorAll('[data-logout]').forEach(button => button.addEventListener('click',async()=>{
    if (workspace && pending.size && !await flush()) return;
    await operation(async()=>{
      await api('/api/auth/logout','POST');
      location.href = user.role==='admin' ? '/admin/login' : '/';
    });
  }));
}
async function showLogin(admin) {
  const info = await api('/api/public');
  const loginInputs = admin
    ? fieldInput('관리자 아이디','username','','required maxlength="120" autocomplete="username" autofocus') +
      fieldInput('비밀번호','password','','type="password" required maxlength="256" autocomplete="current-password"')
    : fieldInput('개인 접속코드','code','','placeholder="개인 접속코드를 입력하세요" required maxlength="128" autocomplete="off" spellcheck="false" autofocus');
  app.innerHTML = `<main class="login-shell"><div class="login-aside">${brand()}<div class="login-aside-copy">
  <h1>AX <span>Challenge</span></h1><p>통합 심사·평가 시스템</p></div><small>${esc(info.name)} · 서류 심사</small></div>
  <section class="login-main"><div class="login-form">
  ${info.demo?'<span class="demo-label">가상 데이터 데모</span>':''}
  <h2>${admin?'관리자 로그인':'심사위원 로그인'}</h2>
  <p class="muted">${admin?'관리자 계정으로 심사 운영 콘솔에 접속합니다.':'심사위원에게 개별 전달된 접속코드를 입력해 주세요.'}</p>
  <form id="login-form">${loginInputs}<button type="submit" class="button primary">${admin?'관리자 로그인':'평가 시작하기'}</button></form>
  <div class="notice error" id="login-error" role="alert"></div>
  <div class="foot"><span class="muted">문의 · ${esc(info.contact)}</span><a href="${admin?'/':'/admin/login'}">${admin?'심사위원 로그인':'관리자 로그인'}</a></div></div></section></main>`;
  bind('login-form','submit',async event=>{
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button');
    button.disabled = true;
    document.querySelector('#login-error').textContent = '';
    try {
      const result = await api('/api/auth/'+(admin?'admin':'judge')+'/login','POST',Object.fromEntries(new FormData(form)));
      location.href = result.redirect;
    } catch (error) {
      document.querySelector('#login-error').textContent=error.message;
      button.disabled=false;
    }
  });
}
/* Judge workspace. Changes are tracked independently for each row and saved in order. */
let workspace;
let categoryId;
let reviewMode = false;
let judgeFilter = 'all';
let query = '';
let lastSaved;
let saving;
let saveTimer;
let saveError = '';
let rows = new Map();
const pending = new Set();
function canEdit() {
  return workspace.contest.phase==='open' && workspace.submission.status!=='submitted';
}
function getRow(project) {
  if (!rows.has(project.id)) rows.set(project.id,{scores:{},comment:'',revision:0,sequence:0});
  return rows.get(project.id);
}
function getField(project) {
  return workspace.categories.find(field=>field.id===project.category_id);
}
function rowStatus(project) {
  const row = getRow(project);
  const criteria = getField(project).criteria;
  const values = criteria.map(c=>row.scores[c.id] ?? '');
  const valid = values.map((value,index)=>/^\d+$/.test(value) && Number(value)<=criteria[index].maximum);
  if (criteria.length && valid.every(Boolean)) return {name:'완료',kind:'complete',total:values.reduce((a,b)=>a+Number(b),0)};
  if (values.some(v=>v!=='') || row.comment) return {name:'평가 중',kind:'partial',total:null};
  return {name:'미평가',kind:'empty',total:null};
}
function validateRow(project) {
  const row = getRow(project);
  const scores = {};
  for (const criterion of getField(project).criteria) {
    const raw = row.scores[criterion.id] ?? '';
    if (raw==='') continue;
    if (!/^\d+$/.test(raw) || Number(raw)>criterion.maximum) return null;
    scores[criterion.id]=Number(raw);
  }
  return {revision:row.revision,scores,comment:row.comment};
}
function updateSavingLabel() {
  const label = document.querySelector('#save-indicator');
  if (!label) return;
  label.textContent = saveError || (saving?'저장 중…':pending.size?'저장 대기 중':lastSaved?'저장 완료 · '+date(lastSaved):'저장한 평가가 없습니다.');
  label.classList.toggle('error',Boolean(saveError));
  const button = document.querySelector('#manual-save');
  if (button) button.textContent = saveError?'다시 저장하기':'임시저장';
}
function schedule(project) {
  getRow(project).sequence += 1;
  pending.add(project.id);
  saveError='';
  clearTimeout(saveTimer);
  saveTimer=setTimeout(()=>void flush(),650);
  updateSavingLabel();
}
async function flush() {
  clearTimeout(saveTimer);
  if (saving) {
    await saving;
    if (saveError) return false;
  }
  if (saving) return flush();
  if (!pending.size) return true;
  saveError='';
  let successful = true;
  saving = (async ()=>{
    for (const id of [...pending]) {
      const project = workspace.projects.find(p=>p.id===id);
      const row = getRow(project);
      const sequence = row.sequence;
      const body = validateRow(project);
      if (!body) {
        saveError='점수 범위를 확인해 주세요.';
        successful = false;
        continue;
      }
      try {
        const result=await api('/api/judge/evaluations/'+id,'PUT',body);
        row.revision=result.revision;
        lastSaved=result.updated_at;
        if (row.sequence===sequence) pending.delete(id);
      } catch (error) {
        saveError=error.message;
        successful=false;
      }
    }
  })();
  updateSavingLabel();
  await saving;
  saving=null;
  updateSavingLabel();
  if (successful && pending.size) return flush();
  return successful;
}
function refreshJudgeCounts() {
  const count = workspace.projects.length;
  const complete = workspace.projects.filter(p=>rowStatus(p).kind==='complete').length;
  document.querySelector('#judge-done').textContent=fmt(complete);
  document.querySelector('#judge-left').textContent=fmt(count-complete);
  document.querySelector('#judge-share').textContent=percent(complete,count)+'%';
  document.querySelector('#judge-progress').value=percent(complete,count);
  for (const tab of document.querySelectorAll('[data-judge-tab]')) {
    const items = workspace.projects.filter(p=>p.category_id===tab.dataset.judgeTab);
    tab.querySelector('small').textContent=items.filter(p=>rowStatus(p).kind==='complete').length+'/'+items.length;
  }
  const final = document.querySelector('#submit-evaluations');
  if (final) final.disabled = !canEdit() || count===0 || complete!==count;
}
function renderJudgeRows() {
  const body = document.querySelector('#judge-table-body');
  if (!body) return;
  const field = workspace.categories.find(item=>item.id===categoryId);
  const items = workspace.projects.filter(project=>
    project.category_id===categoryId && (judgeFilter==='all' || rowStatus(project).kind===judgeFilter)
    && (project.code+' '+project.name).toLowerCase().includes(query.toLowerCase()));
  body.innerHTML = items.map(project=>{
    const row = getRow(project);
    const status = rowStatus(project);
    return `<tr data-project="${project.id}"><td class="pin-code">${esc(project.code)}</td>
    <td class="pin-name"><strong class="project-title" title="${esc(project.name)}">${esc(project.name)}</strong>
    ${project.link?`<a href="${esc(project.link)}" target="_blank" rel="noopener noreferrer" aria-label="${esc(project.name)} 게시판 열기">${icon('external')}</a>`:''}</td>
    ${field.criteria.map(c=>{
      const score = row.scores[c.id] ?? '';
      const invalid = score!=='' && (!/^\d+$/.test(score) || Number(score)>c.maximum);
      const label = `${project.code} ${c.name}, 0~${c.maximum}점`;
      return `<td class="center"><input class="score" type="text" inputmode="numeric" maxlength="4" aria-label="${esc(label)}"
        title="${esc(label)}" placeholder="—" aria-invalid="${invalid}" data-maximum="${c.maximum}"
        data-criterion="${c.id}" value="${esc(score)}" ${canEdit()?'':'readonly'}><span class="field-error" ${invalid?'':'hidden'}>범위 오류</span></td>`;
    }).join('')}
    <td class="center"><strong data-total>${status.total ?? '—'}</strong></td>
    <td class="center"><button type="button" class="button icon-only ${row.comment?'':'plain'}" data-comment="${project.id}" aria-label="${esc(project.code)} 의견 ${row.comment?'보기':'열기'}">${icon('message')}</button></td>
    <td data-row-state>${pill(status.name,status.kind==='complete'?'green':status.kind==='partial'?'orange':'')}</td></tr>`;
  }).join('') || emptyRow((field?.criteria.length ?? 0)+5,'검색 조건에 맞는 출품작이 없습니다.');
}
function judgeTable() {
  const field = workspace.categories.find(item=>item.id===categoryId);
  if (!field) return '<div class="empty">등록된 분야가 없습니다.</div>';
  return `<div class="tabs" aria-label="참가 분야">${workspace.categories.map(f=>`<button class="tab ${f.id===categoryId?'active':''}" aria-pressed="${f.id===categoryId}" data-judge-tab="${esc(f.id)}">${esc(f.name)} <small></small></button>`).join('')}</div>
  <div class="toolbar"><div class="actions"><input type="search" id="judge-search" aria-label="과제 검색" placeholder="과제명 또는 과제번호 검색" value="${esc(query)}">
  <select id="judge-filter" aria-label="평가 상태">${select([['all','전체 상태'],['empty','미평가'],['partial','평가 중'],['complete','완료']],judgeFilter)}</select></div>
  <span class="muted">Tab·Enter로 다음 점수 이동</span></div>
  <div class="table-wrap score-wrap"><table class="score-table"><thead><tr><th class="pin-code" scope="col">과제번호</th><th class="pin-name" scope="col">과제명</th>
  ${field.criteria.map(c=>`<th class="center" scope="col">${esc(c.short_name)} <button class="rubric-help" data-rubric="${c.id}" title="${esc(c.description)}" aria-label="${esc(c.name)} 기준">ⓘ</button><br><small>${c.maximum}점</small></th>`).join('')}
  <th class="center" scope="col">총점</th><th class="center" scope="col">의견</th><th scope="col">평가 상태</th></tr></thead><tbody id="judge-table-body"></tbody></table></div>`;
}
function judgeReview() {
  return `<div class="stack">${workspace.categories.map(field=>{
    const items=workspace.projects.filter(p=>p.category_id===field.id);
    const complete=items.filter(p=>rowStatus(p).kind==='complete').length;
    return `<section class="card"><div class="card-head"><h2>${esc(field.name)}</h2>${pill(complete+' / '+items.length+'건 완료','violet')}</div>
    ${table(['과제번호','과제명','총점','의견','평가 상태'],items.map(p=>{
      const result=rowStatus(p);
      return `<tr><td>${esc(p.code)}</td><td><button type="button" class="button mini" data-go-project="${p.id}">${esc(p.name)}</button></td>
      <td>${result.total ?? '—'}</td><td>${getRow(p).comment?'작성':'—'}</td><td>${pill(result.name,result.kind==='complete'?'green':'')}</td></tr>`;
    }).join(''))}</section>`;
  }).join('')}</div>`;
}
function openJudgeRoute(path) {
  if (location.pathname!==path) history.pushState({},'',path);
  renderJudge();
}
function renderJudge() {
  reviewMode = location.pathname==='/judge/review';
  const isSubmitted=workspace.submission.status==='submitted';
  const showReceipt=isSubmitted && location.pathname==='/judge/submission';
  const judgeActions = (canEdit()?action('임시저장','manual-save'):'') +
    (showReceipt?action('제출 내역 보기','review-evaluations','primary'):
      reviewMode?action('평가표로 돌아가기','judge-back')+(isSubmitted?'':action('최종 제출','submit-evaluations','primary')):
      action('제출 내역 검토','review-evaluations','primary'));
  app.innerHTML = `<header class="topbar judge-header">${brand()}<div>${user.demo?'<span class="demo-label">가상 데이터</span>':''}
  <strong>${esc(user.name)}</strong> <button class="button plain mini" data-logout>${icon('exit')} 로그아웃</button></div></header>
  <main class="content judge-content">
  ${head(showReceipt?'최종 제출':reviewMode?'평가 내역 검토':'출품작 평가',workspace.contest.name+' · 서류 심사',judgeActions)}
  <div class="actions" style="margin-bottom:13px">${pill(isSubmitted?'최종 제출 완료':workspace.submission.status==='reopened'?'재평가 허용':phaseText[workspace.contest.phase],isSubmitted?'green':'violet')}<span class="saved" id="save-indicator" aria-live="polite"></span></div>
  ${workspace.submission.status==='reopened'?`<div class="notice">재평가 사유 · ${esc(workspace.submission.reason)}</div>`:''}
  <div class="card judge-metrics"><div><small>전체 과제</small><strong>${workspace.projects.length}건</strong></div>
  <div><small>평가 완료 / 남은 과제</small><strong><span id="judge-done"></span> / <span id="judge-left"></span>건</strong></div>
  <div><small>평가 진행률</small><strong id="judge-share"></strong><progress id="judge-progress" max="100" aria-label="평가 진행률"></progress></div>
  <div><small>심사 마감 · 한국시간</small><p style="font-weight:700;margin-top:7px">${esc(date(workspace.contest.ends_at))}</p></div></div>
  ${showReceipt?`<section class="card empty-state"><span class="brand-mark">${icon('check')}</span><h2>최종 제출이 완료되었습니다</h2><p class="muted">${esc(date(workspace.submission.submitted_at))} 제출 · 수정 문의는 운영팀으로 연락해 주세요.</p></section>`:
    reviewMode?judgeReview():`<section class="card">${judgeTable()}</section>`}</main>`;
  hookLogout();
  updateSavingLabel();
  renderJudgeRows();
  refreshJudgeCounts();
  bind('manual-save','click',async()=>{
    if (await flush()) notify('임시저장 상태를 확인했습니다.');
  });
  bind('review-evaluations','click',async()=>{
    if (await flush()) openJudgeRoute('/judge/review');
    else notify(saveError,true);
  });
  bind('judge-back','click',()=>openJudgeRoute('/judge/evaluations'));
  bind('judge-search','input',event=>{query=event.target.value;renderJudgeRows();});
  bind('judge-filter','change',event=>{judgeFilter=event.target.value;renderJudgeRows();});
  bind('submit-evaluations','click',()=>{
    modal('전체 평가 결과를 최종 제출하시겠습니까?',
      '<p>최종 제출 이후에는 평가 내용을 직접 수정할 수 없습니다. 수정이 필요한 경우 관리자에게 문의해 주세요.</p>',
      '최종 제출',async()=>{
        if (!await flush()) throw new Error(saveError);
        workspace.submission=await api('/api/judge/submit','POST');
        return ()=>openJudgeRoute('/judge/submission');
      });
  });
}
async function judgeClick(event) {
  const target = event.target.closest('button');
  if (!target) return;
  if (target.dataset.judgeTab) {
    if (!await flush() && pending.size) notify(saveError+' 입력값은 이 화면에 유지됩니다.',true);
    categoryId=target.dataset.judgeTab;
    judgeFilter='all'; query=''; renderJudge(); 
    [...document.querySelectorAll('[data-judge-tab]')].find(tab=>tab.dataset.judgeTab===categoryId)?.focus();
  }
  if (target.dataset.rubric) {
    const criterion=workspace.categories.flatMap(f=>f.criteria).find(c=>c.id===Number(target.dataset.rubric));
    modal(criterion.name,`<p>${esc(criterion.description)}</p><p class="muted">배점 ${criterion.maximum}점</p>`);
  }
  if (target.dataset.comment) {
    const project=workspace.projects.find(p=>p.id===Number(target.dataset.comment));
    const row=getRow(project);
    modal(project.code+' 심사 의견',`<label>과제의 강점, 보완사항 및 기타 의견을 작성해 주세요. (선택)
      <textarea name="comment" maxlength="2000" ${canEdit()?'':'readonly'}>${esc(row.comment)}</textarea></label>`,
      canEdit()?'의견 저장':null,data=>{
        row.comment=String(data.get('comment')).trim();
        schedule(project);
        return renderJudgeRows;
      });
  }
  if (target.dataset.goProject) {
    const project=workspace.projects.find(p=>p.id===Number(target.dataset.goProject));
    categoryId=project.category_id; judgeFilter='all'; query=project.code;
    openJudgeRoute('/judge/evaluations');
    document.querySelector('[data-project="'+project.id+'"] .score')?.focus();
  }
}
function judgeScoreInput(event) {
  const input = event.target;
  if (!input.matches('.score') || !canEdit()) return;
  const tr = input.closest('tr');
  const project=workspace.projects.find(p=>p.id===Number(tr.dataset.project));
  getRow(project).scores[input.dataset.criterion]=input.value;
  const invalid=input.value!=='' && (!/^\d+$/.test(input.value) || Number(input.value)>Number(input.dataset.maximum));
  input.setAttribute('aria-invalid',String(invalid));
  input.nextElementSibling.hidden=!invalid;
  const status=rowStatus(project);
  tr.querySelector('[data-total]').textContent=status.total ?? '—';
  tr.querySelector('[data-row-state]').innerHTML=pill(status.name,status.kind==='complete'?'green':status.kind==='partial'?'orange':'');
  schedule(project); refreshJudgeCounts();
}
async function startJudge() {
  workspace=await api('/api/judge/workspace');
  for (const item of workspace.evaluations) {
    rows.set(item.project_id,{...item,sequence:0});
    if (!lastSaved || item.updated_at>lastSaved) lastSaved=item.updated_at;
  }
  categoryId=workspace.categories[0]?.id;
  if (workspace.submission.status==='submitted' && !location.pathname.endsWith('/review')) {
    history.replaceState({},'', '/judge/submission');
  }
  app.addEventListener('click',judgeClick);
  app.addEventListener('input',judgeScoreInput);
  app.addEventListener('keydown',event=>{
    if (!event.target.matches('.score') || !['Enter','Tab'].includes(event.key)) return;
    const inputs=[...document.querySelectorAll('.score')];
    const next=inputs[inputs.indexOf(event.target)+(event.shiftKey?-1:1)];
    if (next) {event.preventDefault(); next.focus(); next.select();}
  });
  addEventListener('popstate',renderJudge);
  addEventListener('beforeunload',event=>{
    if (pending.size || saving) {event.preventDefault();event.returnValue='';}
  });
  renderJudge();
}
/* Administrator console. Only the results endpoint returns submitted scores. */
let management;
let report;
let resultField;
let chosenFile;
let uploadPreview;
let refreshing;
const adminPath = () => location.pathname.split('/')[2] || 'dashboard';
const adminOptions = () => management.categories.map(f=>[f.id,f.name]);
const categoryLabel = id => management.categories.find(f=>f.id===id)?.name || id;
function judgeStatus(judge) {
  if (!judge.active) return pill('비활성');
  if (judge.submission_status==='submitted') return pill('제출 완료','green');
  if (judge.submission_status==='reopened') return pill('재평가','orange');
  return judge.saved ? pill('진행 중','violet') : pill('미시작');
}
function adminLayout(markup) {
  const page=adminPath();
  app.innerHTML = `<div class="layout"><aside class="sidebar">${brand()}
  <nav class="nav" aria-label="관리자 메뉴">${routes.map(([route,title,visual])=>
    `<a href="/admin/${route}" ${route===page?'aria-current="page"':''}>${icon(visual)}${title}</a>`).join('')}</nav>
  <div class="sidebar-foot"><div class="identity"><span class="avatar">${esc(user.name.slice(0,1).toUpperCase())}</span> 관리자 계정</div>
  <button class="button plain" data-logout>${icon('exit')} 로그아웃</button></div></aside>
  <div><header class="topbar"><strong>${esc(management.contest.name)}</strong><div>${user.demo?'<span class="demo-label">가상 데이터</span>':''}
  ${pill(phaseText[management.contest.phase],management.contest.phase==='open'?'green':'')} <button class="button mini plain" data-logout>${icon('exit')} 로그아웃</button></div></header>
  <main class="content">${markup}</main></div></div>`;
  hookLogout();
}
function dashboardView() {
  const {contest,categories,judges,projects}=management;
  const active=judges.filter(j=>j.active);
  const submissionCount=active.filter(j=>j.submission_status==='submitted').length;
  const completed=active.reduce((count,j)=>count+j.completed,0);
  const projected=active.length*projects.length;
  const breakdown=categories.map(field=>[field.name,projects.filter(p=>p.category_id===field.id).length]);
  const gradients=['#7055e8','#b9a8fa','#9580ef','#d7ccfc','#5945a8'];
  let offset=0;
  const segments=breakdown.map(([,count],i)=>{
    const next=offset+(projects.length?100*count/projects.length:0);
    const segment=`${gradients[i%gradients.length]} ${offset}% ${next}%`;
    offset=next;
    return segment;
  }).filter((_,i)=>breakdown[i][1]>0);
  const donut=segments.length ? `background:conic-gradient(${segments.length===1?segments[0]+', #eeeaf8 100%':segments.join(',')})`:'background:#eeeaf8';
  const deadline=Math.max(0,Math.ceil((new Date(contest.ends_at)-Date.now())/86400000));
  const deadlineLabel=contest.phase==='closed'?'마감됨':deadline?'D−'+deadline:'오늘 마감';
  const cards=[
    ['folder','전체 출품작',fmt(projects.length)+'건',categories.length+'개 참가 분야'],
    ['users','등록 심사위원',fmt(judges.length)+'명','활성 '+active.length+'명'],
    ['check','최종 제출',fmt(submissionCount)+'명','활성 심사위원 중'],
    ['list','최종 제출률',percent(submissionCount,active.length)+'%',submissionCount+' / '+active.length+'명'],
    ['chart','평가 진행률',percent(completed,projected)+'%',completed+' / '+projected+'건'],
  ];
  return head('심사 운영 대시보드','출품작 평가와 심사위원 제출 현황을 확인합니다.',action('새로고침','refresh-dashboard','','refresh'))+
  `<div class="kpis">${cards.map(([glyph,name,value,meta])=>`<div class="card kpi"><div class="kpi-label">${icon(glyph)}${name}</div><strong>${value}</strong><small>${meta}</small></div>`).join('')}</div>
  <div class="dashboard-grid">
    <section class="card"><div class="card-head"><div><h2>심사위원별 평가 진행률</h2><p class="muted">저장된 완료 과제 기준</p></div>${pill(deadlineLabel,'violet')}</div>
    <div class="bar-chart">${active.map(j=>`<div class="bar-line"><span>${esc(j.name)}</span><progress aria-label="${esc(j.name)} 평가 진행률" max="100" value="${percent(j.completed,projects.length)}"></progress><span>${percent(j.completed,projects.length)}%</span></div>`).join('')||'<p class="muted">활성 심사위원이 없습니다.</p>'}</div></section>
    <section class="card"><div class="card-head"><div><h2>참가 분야별 출품작</h2><p class="muted">전체 ${projects.length}건</p></div></div>
    <div class="donut-layout"><div class="donut" style="${donut}" aria-hidden="true"><div><strong>${projects.length}</strong><small>전체 출품작</small></div></div>
    <div class="legend">${breakdown.map(([name,count],i)=>`<div><span><i style="background:${gradients[i%gradients.length]}"></i>${esc(name)}</span><b>${count}건</b></div>`).join('')}</div></div></section>
  </div>
  <section class="card"><div class="card-head"><div><h2>심사위원별 제출 현황</h2><p class="muted">심사 마감 · ${esc(date(contest.ends_at))} (KST)</p></div><a class="button mini" href="/admin/judges">심사위원 관리</a></div>
  ${table(['심사위원','전체 과제','평가 완료','진행률','제출 상태','제출 시각','최근 저장','관리'],
    judges.map(j=>`<tr><td><strong>${esc(j.name)}</strong></td><td>${projects.length}건</td><td>${j.completed}건</td>
    <td>${percent(j.completed,projects.length)}%</td><td>${judgeStatus(j)}</td><td>${esc(date(j.submitted_at))}</td>
    <td>${esc(date(j.last_saved))}</td><td>${j.active&&j.submission_status==='submitted'?'<a href="/admin/results">결과 조회</a>':'—'}</td></tr>`).join(''))}</section>`;
}
function projectView() {
  const {projects,contest}=management;
  const locked=contest.locked;
  return head('출품작 관리','분야별 출품작 목록을 등록하고 확인합니다.',
    '<a class="button" href="/api/admin/projects/template">'+icon('download')+' 등록 양식</a>'+
    (!locked?action('출품작 추가','create-project','primary','plus'):''))+
  (locked?'<div class="notice">심사 시작과 함께 출품작 목록이 확정되었습니다.</div>':
    `<section class="card card-pad stack" style="margin-bottom:15px"><h2>Excel 일괄 등록</h2>
    <label class="drop" id="drop-zone">등록할 .xlsx 파일을 선택하거나 여기로 끌어다 놓으세요.
      <input id="project-file" type="file" accept=".xlsx"></label>
    <div class="actions">${action('미리보기','preview-upload')}${uploadPreview&&uploadPreview.invalid===0?action('최종 등록','confirm-upload','primary'):''}
    <small id="file-name">${esc(chosenFile?.name ?? '')}</small></div>
    ${uploadPreview?`<p class="muted">정상 ${uploadPreview.valid}건 · 오류 ${uploadPreview.invalid}건</p>
    ${table(['행','과제번호','분야','과제명','검증'],uploadPreview.rows.map(row=>`<tr><td>${row.row}</td><td>${esc(row.project.code)}</td>
    <td>${esc(categoryLabel(row.project.category_id))}</td><td>${esc(row.project.name)}</td><td>${row.error?esc(row.error):pill('정상','green')}</td></tr>`).join(''))}`:''}</section>`)+
  `<section class="card"><div class="card-head"><h2>등록 출품작 <small>${projects.length}건</small></h2></div>
  ${table(['과제번호','과제명','참가 분야','순서','링크','비고','관리'],
    projects.map(p=>`<tr><td>${esc(p.code)}</td><td><strong>${esc(p.name)}</strong></td><td>${esc(categoryLabel(p.category_id))}</td>
    <td>${p.position}</td><td>${p.link?`<a href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">게시판 ${icon('external')}</a>`:'—'}</td>
    <td class="wrap">${esc(p.note)||'—'}</td><td>${locked?'—':`<div class="actions"><button class="button mini" data-edit-project="${p.id}">수정</button><button class="button mini danger" data-delete-project="${p.id}">삭제</button></div>`}</td></tr>`).join(''))}</section>`;
}
function openProject(project={}) {
  const id=project.id;
  modal(id?'출품작 수정':'출품작 추가',`<div class="fields">
    ${fieldInput('과제번호','code',project.code,'required maxlength="40"')}
    <label>참가 분야<select name="category_id" required>${select(adminOptions(),project.category_id)}</select></label>
    ${fieldInput('과제명','name',project.name,'required maxlength="180"')}
    ${fieldInput('표시 순서','position',project.position??0,'type="number" required min="0" max="99999"')}
    ${fieldInput('게시판 링크','link',project.link,'type="url" maxlength="1000"')}
    ${fieldInput('참가자·부서','participant',project.participant,'maxlength="120"')}
    <label class="wide">비고<textarea name="note" maxlength="500">${esc(project.note)}</textarea></label></div>`,'저장',
    async fd=>{
      const body=Object.fromEntries(fd); body.position=Number(body.position);
      await api('/api/admin/projects'+(id?'/'+id:''),id?'PATCH':'POST',body);
      return ()=>void reloadAdmin('출품작을 저장했습니다.');
    });
}
function judgesView() {
  return head('심사위원 관리','접속코드를 발급하고 제출 상태를 관리합니다.',action('심사위원 등록','add-judge','primary','plus'))+
  `<section class="card">${table(['심사위원','활성 상태','평가 완료','제출 상태','최근 접속','관리'],
    management.judges.map(j=>`<tr><td><strong>${esc(j.name)}</strong></td><td>${j.active?'활성':'비활성'}</td>
    <td>${j.completed} / ${management.projects.length}건</td><td>${judgeStatus(j)}</td><td>${esc(date(j.last_login))}</td>
    <td><div class="actions"><button class="button mini" data-edit-judge="${j.id}">수정</button>
    <button class="button mini" data-reset-judge="${j.id}">코드 재발급</button>
    ${j.submission_status==='submitted'?`<button class="button mini" data-reopen-judge="${j.id}">재평가 허용</button>`:''}</div></td></tr>`).join(''))}</section>`;
}
function showCode(code) {
  modal('심사위원 접속코드',`<p>접속코드를 복사해 해당 심사위원에게 개별 전달해 주세요. 이 화면을 닫으면 원문을 다시 볼 수 없습니다.</p>
  <label>발급된 접속코드 <input readonly value="${esc(code)}" id="generated-code"></label>`);
  document.querySelector('#generated-code').addEventListener('click',event=>event.target.select());
}
function criteriaView() {
  const locked=management.contest.locked;
  return head('평가 기준 관리','분야별 평가 항목과 최대 배점을 관리합니다.',locked?'':action('참가 분야 추가','new-category','primary','plus'))+
  (locked?'<div class="notice">확정된 평가 기준은 심사 종료 후에도 유지됩니다. 본선 후보 수는 환경 설정에서 변경할 수 있습니다.</div>':'')+
  `<div class="stack">${management.categories.map(f=>`<section class="card"><div class="card-head"><div><h2>${esc(f.name)}</h2><p class="muted">
  버전 ${f.version} · 합계 ${f.criteria.reduce((sum,c)=>sum+c.maximum,0)}점</p></div>
  ${locked?'':`<button class="button" data-edit-criteria="${esc(f.id)}">평가표 수정</button>`}</div>
  ${table(['순서','평가 항목','약칭','세부 기준','배점'],f.criteria.map(c=>`<tr>
  <td>${c.position+1}</td><td>${esc(c.name)}</td><td>${esc(c.short_name)}</td><td class="wrap">${esc(c.description)}</td><td>${c.maximum}점</td></tr>`).join(''))}</section>`).join('')}</div>`;
}
function criterionEditor(c={}) {
  return `<div class="criteria-item">
    ${fieldInput('항목명','criterion-name',c.name,'required maxlength="100"')}
    ${fieldInput('약칭','criterion-short',c.short_name,'required maxlength="40"')}
    ${fieldInput('세부 기준','criterion-description',c.description,'required maxlength="500"')}
    ${fieldInput('배점','criterion-maximum',c.maximum,'type="number" required min="1" max="100"')}
    <div class="actions"><button class="button mini" type="button" data-order="-1" aria-label="항목 위로">↑</button>
    <button class="button mini" type="button" data-order="1" aria-label="항목 아래로">↓</button>
    <button class="button mini danger" type="button" data-remove-criterion>삭제</button></div></div>`;
}
function openCriteria(field) {
  modal(field?'평가 기준 수정':'참가 분야 추가',`<div class="stack">
    <div class="fields">
    ${fieldInput('분야 코드','id',field?.id,'required maxlength="12" '+(field?'readonly':''))}
    ${fieldInput('분야명','name',field?.name,'required maxlength="60"')}
    ${fieldInput('분야 순서','position',field?.position??management.categories.length,'type="number" required min="0" max="99999"')}
    ${fieldInput('본선 후보 수','cutoff',field?.cutoff??0,'type="number" required min="0" max="99999"')}</div>
    <div id="criteria-editor" class="stack">${(field?.criteria.length?field.criteria:[{}]).map(criterionEditor).join('')}</div>
    <div class="actions">${action('항목 추가','add-criterion','','plus')}<small id="rubric-maximum"></small></div></div>`,'평가표 저장',
    async fd=>{
      const names=fd.getAll('criterion-name'), shorts=fd.getAll('criterion-short'), descriptions=fd.getAll('criterion-description'), maxima=fd.getAll('criterion-maximum');
      const newId=String(fd.get('id')).trim();
      if (!/^[A-Z0-9_-]{1,12}$/.test(newId)) throw new Error('분야 코드에는 대문자, 숫자, 하이픈, 밑줄을 사용해 주세요.');
      if (!field && management.categories.some(item=>item.id===newId)) throw new Error('이미 등록된 분야 코드입니다.');
      await api('/api/admin/criteria/'+encodeURIComponent(newId),'PUT',{
        name:fd.get('name'),position:Number(fd.get('position')),cutoff:Number(fd.get('cutoff')),
        criteria:names.map((name,i)=>({name,short_name:shorts[i],description:descriptions[i],maximum:Number(maxima[i])})),
      });
      return ()=>void reloadAdmin('평가표를 저장했습니다.');
    });
  dialog.style.width = 'min(95vw, 900px)';
  dialog.addEventListener('close',()=>dialog.style.removeProperty('width'),{once:true});
  const items = document.querySelector('#criteria-editor');
  const updateSum=()=>document.querySelector('#rubric-maximum').textContent='배점 합계 '+[...items.querySelectorAll('[name=criterion-maximum]')].reduce((total,input)=>total+Number(input.value),0)+' / 100점';
  updateSum();
  items.oninput=updateSum;
  items.onclick=event=>{
    const button=event.target.closest('button');
    if (!button) return;
    const row=button.closest('.criteria-item');
    if (button.hasAttribute('data-remove-criterion')) row.remove();
    else if (button.dataset.order==='-1' && row.previousElementSibling) items.insertBefore(row,row.previousElementSibling);
    else if (button.dataset.order==='1' && row.nextElementSibling) items.insertBefore(row.nextElementSibling,row);
    updateSum();
  };
  bind('add-criterion','click',()=>{items.insertAdjacentHTML('beforeend',criterionEditor());updateSum();});
}
function settingsView() {
  const contest=management.contest;
  const seoulInput=value => new Date(new Date(value).getTime()+9*3600000).toISOString().slice(0,16);
  return head('환경 설정','콘테스트 정보, 평가 기간 및 본선 후보 기준을 설정합니다.')+
    `<div class="card card-pad settings"><form id="settings-form" class="stack"><div class="fields">
    ${fieldInput('콘테스트 이름','name',contest.name,'required maxlength="120"')}
    ${fieldInput('문의처','contact',contest.contact,'required maxlength="150"')}
    ${fieldInput('시작 시각 (KST)','starts_at',seoulInput(contest.starts_at),'type="datetime-local" required')}
    ${fieldInput('종료 시각 (KST)','ends_at',seoulInput(contest.ends_at),'type="datetime-local" required')}
    <label>운영 상태<select name="state">${select([...(contest.locked?[]:[['draft','준비 중']]),['open','오픈'],['closed','마감']],contest.state)}</select></label>
    ${management.categories.map(f=>fieldInput(f.name+' 본선 후보 수','cutoff_'+f.id,f.cutoff,'type="number" required min="0" max="99999"')).join('')}
    </div><div class="notice">오픈하면 출품작과 배점이 확정됩니다. 설정된 시작·종료 시각 안에서 평가할 수 있습니다.</div>
    <div class="actions"><button class="button primary" type="submit">설정 저장</button></div></form></div>`;
}
function resultsView() {
  const provisional=report.final?'최종 결과':report.submitted?'잠정 결과':'집계 대기';
  const projectId=Number(location.pathname.split('/')[3]);
  if (projectId) {
    const field=report.categories.find(f=>f.results.some(p=>p.id===projectId));
    const project=field?.results.find(p=>p.id===projectId);
    if (!project) return head('출품작 결과','출품작을 찾을 수 없습니다.','<a class="button" href="/admin/results">결과 목록</a>');
    return head(project.name,project.code+' · '+field.name,'<a class="button" href="/admin/results">결과 목록</a>')+
      `<div class="details-grid">${[['평균 점수',fmt(project.average,2)],['분야 순위',project.rank??'—'],['반영 인원',project.count+'명']].map(([name,value])=>`<div class="card kpi"><small>${name}</small><strong>${value}</strong></div>`).join('')}</div>
      <div class="notice">${provisional} · 최종 제출한 활성 심사위원 ${project.count}명 반영</div>
      <section class="card">${table(['심사위원',...field.criteria.map(c=>c.short_name+' / '+c.maximum+'점'),'총점','심사 의견','제출 시각'],
      project.evaluations.map(row=>`<tr><td>${esc(row.judge_name)}</td>${field.criteria.map(c=>`<td>${row.scores[c.id]??'—'}</td>`).join('')}
      <td>${row.total}</td><td class="wrap">${esc(row.comment)||'—'}</td><td>${esc(date(row.submitted_at))}</td></tr>`).join('')+
      (project.count?`<tr><td><strong>항목 평균</strong></td>${field.criteria.map(c=>`<td>${fmt(project.evaluations.reduce((sum,row)=>sum+row.scores[c.id],0)/project.count,2)}</td>`).join('')}
      <td><strong>${fmt(project.average,2)}</strong></td><td colspan="2"></td></tr>`:''))
      }</section>`;
  }
  const field=report.categories.find(f=>f.id===resultField) || report.categories[0];
  const judges=report.judges;
  const base=head('심사 결과','최종 제출된 점수와 심사 의견을 분야별로 확인합니다.',
    '<a class="button primary" href="/api/admin/export">'+icon('download')+' Excel 다운로드</a>')+
    `<div class="notice"><strong>${provisional}</strong> · 반영 ${report.submitted} / 활성 ${judges.length}명${field?.cutoff_tie?' · 본선 후보 경계에 공동 순위가 있습니다.':''}</div>`;
  if (!field) return base+'<div class="card empty">등록된 분야가 없습니다.</div>';
  return base+`<section class="card"><div class="tabs" aria-label="결과 분야">
    ${report.categories.map(f=>`<button class="tab ${f.id===field.id?'active':''}" aria-pressed="${f.id===field.id}" data-result-tab="${esc(f.id)}">${esc(f.name)}</button>`).join('')}</div>
    ${table(['순위','과제번호','과제명',...judges.map(j=>j.name),'평균 점수','반영 인원','본선 후보'],
    field.results.map(p=>`<tr><td>${p.rank??'—'}</td><td>${esc(p.code)}</td>
    <td><a class="link-dark" href="/admin/results/${p.id}">${esc(p.name)}</a></td>
    ${judges.map(j=>`<td>${p.evaluations.find(e=>e.judge_id===j.id)?.total ?? '—'}</td>`).join('')}
    <td><strong>${fmt(p.average,2)}</strong></td><td>${p.count}명</td><td>${p.candidate?pill('후보','violet'):'—'}</td></tr>`).join(''))}</section>`;
}
function renderAdmin() {
  const views={dashboard:dashboardView,projects:projectView,judges:judgesView,criteria:criteriaView,settings:settingsView,results:resultsView};
  adminLayout(views[adminPath()]());
  bind('refresh-dashboard','click',()=>void reloadAdmin('최신 진행 현황을 불러왔습니다.'));
  bind('create-project','click',()=>openProject());
  bind('project-file','change',event=>chooseFile(event.target.files[0]));
  bind('drop-zone','dragover',event=>event.preventDefault());
  bind('drop-zone','drop',event=>{event.preventDefault();chooseFile(event.dataTransfer.files[0]);});
  bind('preview-upload','click',()=>void operation(async()=>{
    if (!chosenFile) throw new Error('Excel 파일을 선택해 주세요.');
    uploadPreview=await api('/api/admin/projects/preview','POST',chosenFile);
    renderAdmin();
  }));
  bind('confirm-upload','click',()=>{
    modal('출품작 일괄 등록',`<p>미리보기에서 검증된 ${uploadPreview.valid}건을 등록합니다.</p>`,'최종 등록',async()=>{
      const result=await api('/api/admin/projects/import','POST',chosenFile);
      chosenFile=null; uploadPreview=null;
      return ()=>void reloadAdmin(result.registered+'건을 등록했습니다.');
    });
  });
  bind('add-judge','click',()=>{
    modal('심사위원 등록',fieldInput('심사위원 이름','name','','required maxlength="80"'),'등록 및 코드 발급',async fd=>{
      const result=await api('/api/admin/judges','POST',Object.fromEntries(fd));
      return ()=>{void reloadAdmin();showCode(result.code);};
    });
  });
  bind('new-category','click',()=>openCriteria());
  bind('settings-form','submit',event=>{
    event.preventDefault();
    const form=Object.fromEntries(new FormData(event.currentTarget));
    form.cutoffs=Object.fromEntries(management.categories.map(f=>[f.id,Number(form['cutoff_'+f.id])]));
    for (const key of ['starts_at','ends_at']) form[key]+=':00+09:00';
    const update=async()=>{
      await api('/api/admin/settings','PATCH',form);
      return ()=>void reloadAdmin('설정을 저장했습니다.');
    };
    if (form.state==='open' && !management.contest.locked) {
      modal('심사 오픈', '<p>출품작 목록과 평가표를 확정하고 지정한 기간에 심사를 엽니다.</p>','심사 오픈',update);
    } else {
      void operation(async()=>{const after=await update();after();});
    }
  });
}
function chooseFile(file) {
  if (!file) return;
  if (!/\.xlsx$/i.test(file.name) || file.size>2*1024*1024) {
    notify('2MB 이하의 .xlsx 파일을 선택해 주세요.',true); return;
  }
  chosenFile=file; uploadPreview=null; renderAdmin();
}
async function reloadAdmin(message='') {
  if (refreshing) await refreshing;
  refreshing=operation(async()=>{
    const responses=await Promise.all([api('/api/admin/dashboard'),adminPath()==='results'?api('/api/admin/results'):null]);
    [management,report]=responses;
    renderAdmin();
    if (message) notify(message);
    return true;
  });
  const ok=await refreshing;
  refreshing=null;
  if (!ok && !management) app.innerHTML='<main class="failure"><p>심사 데이터를 불러올 수 없습니다.</p><a class="button" href="/admin/login">관리자 로그인</a></main>';
}
function manageClick(event) {
  const target=event.target.closest('button');
  if (!target) return;
  const {editProject,deleteProject,editJudge,resetJudge,reopenJudge,editCriteria,resultTab}=target.dataset;
  if (editProject) openProject(management.projects.find(p=>p.id===Number(editProject)));
  if (deleteProject) {
    const project=management.projects.find(p=>p.id===Number(deleteProject));
    modal('출품작 삭제',`<p>${esc(project.code)} · ${esc(project.name)}를 삭제하시겠습니까?</p>`,'삭제',async()=>{
      await api('/api/admin/projects/'+project.id,'DELETE');
      return ()=>void reloadAdmin('출품작을 삭제했습니다.');
    });
  }
  if (editJudge) {
    const judge=management.judges.find(j=>j.id===Number(editJudge));
    modal('심사위원 수정',`<div class="stack">${fieldInput('심사위원 이름','name',judge.name,'required maxlength="80"')}
    <label>계정 상태<select name="active">${select([['1','활성'],['0','비활성']],String(judge.active))}</select></label>
    <small>비활성화하면 현재 세션이 종료되고 해당 평가가 공식 집계에서 제외됩니다.</small></div>`,'저장',async fd=>{
      await api('/api/admin/judges/'+judge.id,'PATCH',{name:fd.get('name'),active:fd.get('active')==='1'});
      return ()=>void reloadAdmin('심사위원 정보를 저장했습니다.');
    });
  }
  if (resetJudge) {
    modal('접속코드 재발급','<p>기존 접속코드와 로그인 세션을 만료하고 새 코드를 발급합니다.</p>','새 코드 발급',async()=>{
      const result=await api('/api/admin/judges/'+resetJudge+'/reset-code','POST',{});
      return ()=>showCode(result.code);
    });
  }
  if (reopenJudge) {
    modal('재평가 허용','<p>기존 평가를 보존합니다. 새로 제출하기 전까지 기존 점수는 집계에서 제외됩니다.</p>'+
      '<label>재평가 사유<textarea name="reason" required maxlength="500"></textarea></label>','재평가 허용',async fd=>{
        await api('/api/admin/judges/'+reopenJudge+'/reopen','POST',{reason:fd.get('reason')});
        return ()=>void reloadAdmin('재평가를 허용했습니다.');
      });
  }
  if (editCriteria) openCriteria(management.categories.find(f=>f.id===editCriteria));
  if (resultTab) {resultField=resultTab;renderAdmin();[...document.querySelectorAll('[data-result-tab]')].find(b=>b.dataset.resultTab===resultTab)?.focus();}
}
async function start() {
  if (location.pathname==='/' || location.pathname==='/admin/login') {
    await showLogin(location.pathname.includes('admin')); return;
  }
  user=await api('/api/auth/me');
  if (user.role==='judge') await startJudge();
  else {
    app.addEventListener('click',manageClick);
    await reloadAdmin();
    if (adminPath()==='dashboard') {
      setInterval(()=>{if (!document.hidden && !dialog.open && !refreshing) void reloadAdmin();},30000);
    }
  }
}
start().catch(error=>{
  app.innerHTML=`<main class="failure"><p>${esc(error.message)}</p><a class="button" href="/">로그인</a></main>`;
});
