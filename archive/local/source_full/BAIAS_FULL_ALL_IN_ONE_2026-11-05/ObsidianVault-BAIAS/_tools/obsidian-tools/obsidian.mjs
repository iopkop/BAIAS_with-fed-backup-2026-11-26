#!/usr/bin/env node
// obsidian-tools: project -> Obsidian vault sync + status for DSH agents
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';

const HOME = os.homedir();
const CONFIG_DIR = path.join(HOME, '.config', 'obsidian-tools');
const CONFIG_PATH = path.join(CONFIG_DIR, 'config.json');
const DEFAULT_VAULT = path.join(HOME, 'ObsidianVault');
const TOOL_VERSION = '1.1.0';

const TEXT_EXT = new Set(['.py','.pyi','.js','.mjs','.cjs','.ts','.tsx','.jsx','.json','.yaml','.yml','.toml','.ini','.cfg','.conf','.md','.txt','.rst','.sh','.bash','.zsh','.fish','.ps1','.bat','.cmd','.sql','.html','.htm','.css','.scss','.less','.vue','.svelte','.go','.rs','.java','.kt','.kts','.c','.h','.cc','.cpp','.hpp','.cs','.rb','.php','.lua','.pl','.r','.jl','.swift','.dart','.ex','.exs','.erl','.hrl','.clj','.scala','.groovy','.gradle','.xml','.graphql','.gql','.proto','.tf','.tfvars','.properties','.env.example','.editorconfig','.gitignore','.dockerignore']);
const TEXT_NAMES = new Set(['Dockerfile','Makefile','makefile','GNUmakefile','LICENSE','LICENCE','README','CHANGELOG','AUTHORS','NOTICE','Procfile','Vagrantfile','Gemfile','Rakefile','CMakeLists.txt','pyproject.toml','poetry.lock'.replace('poetry.lock','PKG-INFO')]);
const LANG = { '.py':'python','.pyi':'python','.js':'javascript','.mjs':'javascript','.cjs':'javascript','.ts':'typescript','.tsx':'typescript','.jsx':'javascript','.json':'json','.yaml':'yaml','.yml':'yaml','.toml':'toml','.ini':'ini','.cfg':'ini','.conf':'config','.md':'markdown','.txt':'text','.rst':'rst','.sh':'shell','.bash':'shell','.zsh':'shell','.fish':'shell','.ps1':'powershell','.sql':'sql','.html':'html','.htm':'html','.css':'css','.scss':'scss','.less':'less','.vue':'vue','.svelte':'svelte','.go':'go','.rs':'rust','.java':'java','.kt':'kotlin','.c':'c','.h':'c','.cc':'cpp','.cpp':'cpp','.hpp':'cpp','.cs':'csharp','.rb':'ruby','.php':'php','.lua':'lua','.r':'r','.swift':'swift','.dart':'dart','.xml':'xml','.graphql':'graphql','.proto':'protobuf','.tf':'terraform','.properties':'properties' };

function parseArgs(argv){ const a={_:[]}; for(let i=0;i<argv.length;i++){ const s=argv[i]; if(s.startsWith('--')){ const eq=s.indexOf('='); if(eq>0){ a[s.slice(2,eq)]=s.slice(eq+1); } else if(i+1<argv.length && !argv[i+1].startsWith('--')){ a[s.slice(2)]=argv[++i]; } else a[s.slice(2)]=true; } else a._.push(s); } return a; }
function expand(p){ if(!p) return p; if(p==='~') return HOME; if(p.startsWith('~/')) return path.join(HOME,p.slice(2)); return path.resolve(p); }
function relPosix(a,b){ return path.relative(a,b).split(path.sep).join('/'); }
function globRe(g){ return new RegExp('^'+g.replace(/[.+^${}()|[\]\\]/g,'\\$&').replace(/\*/g,'.*').replace(/\?/g,'.')+'$'); }
function yq(s){ return JSON.stringify(String(s)); }
function nowIso(){ return new Date().toISOString(); }
function shortHash(s){ return crypto.createHash('sha256').update(s).digest('hex').slice(0,16); }
function humanBytes(n){ if(n<1024) return n+' B'; if(n<1048576) return (n/1024).toFixed(1)+' KB'; return (n/1048576).toFixed(1)+' MB'; }
function countLines(s){ if(s==='') return 0; let n=0; for(let i=0;i<s.length;i++) if(s.charCodeAt(i)===10) n++; return n+1; }

function defaultConfig(){ return { version:1, vault:DEFAULT_VAULT, projects:[], sync:{ mode:'full', maxFileBytes:262144, excludeDirs:['node_modules','.git','.hg','.svn','.venv','venv','env','__pycache__','.mypy_cache','.pytest_cache','.ruff_cache','.tox','dist','build','out','target','bin','obj','.next','.nuxt','.svelte-kit','coverage','.cache','.idea','.vscode','.terraform','.gradle','.dart_tool'], excludeGlobs:['*.min.js','*.min.css','*.map','*.lock','*.log','*.tmp','*.bak','*.tar','*.tar.gz','*.tgz','*.zip','*.gz','*.7z','*.rar','*.png','*.jpg','*.jpeg','*.gif','*.webp','*.svg','*.ico','*.pdf','*.woff','*.woff2','*.ttf','*.eot','*.mp4','*.mp3','*.wav','*.sqlite','*.db','*.pyc','*.so','*.dll','*.dylib','*.o','*.a'], secretGlobs:['.env','.env.*','*.pem','*.key','*.p12','*.pfx','id_rsa*','id_ed25519*','*.kdbx','credentials*','secrets*','*token*'], textExtensions:[...TEXT_EXT], maxTotalBytes:52428800 } }; }

async function loadConfig(){ try{ const c=JSON.parse(await fsp.readFile(CONFIG_PATH,'utf8')); const d=defaultConfig(); return { ...d, ...c, sync:{...d.sync, ...(c.sync||{})} }; }catch{ return null; } }
async function saveConfig(c){ await fsp.mkdir(CONFIG_DIR,{recursive:true}); await fsp.writeFile(CONFIG_PATH, JSON.stringify(c,null,2)+'\n'); }
async function ensureConfig(){ let c=await loadConfig(); if(!c){ c=defaultConfig(); await saveConfig(c); } return c; }
function vaultOf(cfg,args){ return expand(args.vault || args.v || cfg.vault || DEFAULT_VAULT); }
function isExcludedDir(name, sync){ return (sync.excludeDirs||[]).includes(name); }
function matchAny(rel, base, globs){ for(const g of globs||[]){ const re=globRe(g); if(re.test(base)||re.test(rel)) return true; } return false; }
function isExcludedFile(rel, sync){ const base=rel.split('/').pop(); if(matchAny(rel,base,sync.excludeGlobs)) return true; if(matchAny(rel,base,sync.secretGlobs)) return true; return false; }
function isTextCandidate(rel, sync){ const base=rel.split('/').pop(); const ext=path.extname(base).toLowerCase(); if((sync.textExtensions||[...TEXT_EXT]).includes(ext)) return true; if(TEXT_NAMES.has(base)) return true; if(!ext && base.length<=40 && /^[A-Z][A-Z0-9_-]*$/.test(base)) return true; return false; }
function langOf(rel){ const base=rel.split('/').pop(); const ext=path.extname(base).toLowerCase(); if(LANG[ext]) return LANG[ext]; if(base==='Dockerfile') return 'docker'; if(base==='Makefile') return 'make'; return ext.replace('.','')||'text'; }
function sanitizeSeg(s){ s=String(s).replace(/[\u0000-\u001f]/g,''); s=s.replace(/[\[\]#^|\\]/g,'_'); if(s==='') s='_'; if(s.length>90){ const ext=path.extname(s); s=s.slice(0,80)+'-'+shortHash(s).slice(0,8)+ext; } return s; }
function noteRelFor(name, rel){ return 'Projects/'+sanitizeSeg(name)+'/Files/'+rel.split('/').map(sanitizeSeg).join('/')+'.md'; }
function linkFor(noteRel, label){ const t=noteRel.replace(/\.md$/,''); const l=String(label).replace(/[|\]]/g,'/'); return '[['+t+'|'+l+']]'; }
function fenceFor(content){ let max=0; for(const m of content.match(/`+/g)||[]) max=Math.max(max,m.length); return '`'.repeat(Math.max(3,max+1)); }

async function scanProject(project, sync){
  const root=expand(project.path); const out=[];
  async function walk(dir){
    let ents; try{ ents=await fsp.readdir(dir,{withFileTypes:true}); }catch{ return; }
    for(const e of ents){ const abs=path.join(dir,e.name); const rel=relPosix(root,abs);
      if(e.isSymbolicLink()) continue;
      if(e.isDirectory()){ if(isExcludedDir(e.name,sync)) continue; await walk(abs); continue; }
      if(!e.isFile()) continue;
      if(isExcludedFile(rel,sync)) continue;
      if(!isTextCandidate(rel,sync)) continue;
      let st; try{ st=await fsp.stat(abs); }catch{ continue; }
      if(st.size>sync.maxFileBytes) continue;
      out.push({ abs, rel, size:st.size, mtimeMs:st.mtimeMs });
    }
  }
  await walk(root);
  out.sort((a,b)=>a.rel.localeCompare(b.rel));
  return out;
}

async function readTextFile(abs){ let buf; try{ buf=await fsp.readFile(abs); }catch{ return null; } if(buf.includes(0)) return null; const s=buf.toString('utf8'); if(s.length && s.includes('\uFFFD')){ const bad=(s.match(/\uFFFD/g)||[]).length; if(bad/Math.max(s.length,1)>0.01) return null; } return s; }

function renderFileNote(project, e, content){
  const lang=langOf(e.rel); const fence=fenceFor(content);
  const fm=['---','project: '+yq(project.name),'file: '+yq(e.rel),'lang: '+yq(lang),'size: '+e.size,'lines: '+countLines(content),'mtime: '+yq(new Date(e.mtimeMs).toISOString()),'sha256: '+shortHash(content),'tags:','  - project/'+sanitizeSeg(project.name).replace(/\s+/g,'-'),'  - lang/'+lang,'generated: true','---',''].join('\n');
  const crumbs='> Проект: '+linkFor('Projects/'+sanitizeSeg(project.name)+'/_Index.md', project.name)+' · Структура: '+linkFor('Projects/'+sanitizeSeg(project.name)+'/Structure.md','Structure')+' · Файл: `'+e.rel+'`';
  return fm+'# '+e.rel+'\n\n'+crumbs+'\n\n'+fence+lang+'\n'+content.replace(/\s+$/,'')+'\n'+fence+'\n';
}

function projectPaths(name){ const base='Projects/'+sanitizeSeg(name); return { base, index:base+'/_Index.md', structure:base+'/Structure.md', files:base+'/Files', team:base+'/Team' }; }

function buildTree(entries){ const root={ dirs:new Map(), files:[] }; for(const e of entries){ const parts=e.rel.split('/'); let node=root; for(let i=0;i<parts.length-1;i++){ const p=parts[i]; if(!node.dirs.has(p)) node.dirs.set(p,{dirs:new Map(),files:[]}); node=node.dirs.get(p); } node.files.push(e); } return root; }
function renderTree(node, project, depth=0, lines=[]){
  const pad='  '.repeat(depth);
  const dirs=[...node.dirs.entries()].sort((a,b)=>a[0].localeCompare(b[0]));
  for(const [name,child] of dirs){ lines.push(pad+'- 📁 **'+name+'/**'); renderTree(child,project,depth+1,lines); }
  const files=[...node.files].sort((a,b)=>a.rel.localeCompare(b.rel));
  for(const f of files){ lines.push(pad+'- 📄 '+linkFor(noteRelFor(project.name,f.rel), f.rel.split('/').pop())+' · '+humanBytes(f.size)); }
  return lines;
}

function statsFor(entries, contents){ const langs={}; let totalBytes=0, totalLines=0; for(const e of entries){ const l=langOf(e.rel); langs[l]=langs[l]||{files:0,bytes:0,lines:0}; langs[l].files++; langs[l].bytes+=e.size; totalBytes+=e.size; const c=contents.get(e.rel); if(c!=null){ const n=countLines(c); totalLines+=n; langs[l].lines+=n; } } return { langs, totalBytes, totalLines }; }
function fmtTable(langs){ const rows=Object.entries(langs).sort((a,b)=>b[1].bytes-a[1].bytes).map(([l,v])=>'| '+l+' | '+v.files+' | '+v.lines+' | '+humanBytes(v.bytes)+' |'); return ['| Язык | Файлов | Строк | Размер |','|---|---:|---:|---:|',...rows].join('\n'); }
function entryPoints(entries){ const names=new Set(['README.md','README.rst','README.txt','pyproject.toml','package.json','Dockerfile','docker-compose.yml','Makefile','alembic.ini','main.py','app.py','manage.py','Cargo.toml','go.mod','pom.xml','build.gradle']); return entries.filter(e=>names.has(e.rel.split('/').pop())).slice(0,20); }

function renderProjectIndex(project, entries, contents, state, syncedAt){
  const p=projectPaths(project.name); const st=statsFor(entries,contents); const tree=buildTree(entries);
  const recent=[...entries].sort((a,b)=>b.mtimeMs-a.mtimeMs).slice(0,10);
  const eps=entryPoints(entries);
  const lines=[];
  lines.push('---','project: '+yq(project.name),'path: '+yq(expand(project.path)),'synced: '+yq(syncedAt),'generated: true','---','');
  lines.push('# '+project.name+' — обзор','');
  if(project.description) lines.push(project.description.trim(),'');
  lines.push('Обновлено: `'+syncedAt+'` · Файлов: **'+entries.length+'** · Строк: **'+st.totalLines+'** · Объём: **'+humanBytes(st.totalBytes)+'**','');
  lines.push('## Быстрые ссылки','', '- '+linkFor(p.structure,'Структура проекта'), '- '+linkFor(p.team+'/Status.md','Статус команды'), '- '+linkFor(p.team+'/Tasks.md','Задачи'), '- '+linkFor(p.team+'/Decisions.md','Решения'), '');
  if(eps.length){ lines.push('## Точки входа',''); for(const e of eps) lines.push('- '+linkFor(noteRelFor(project.name,e.rel), e.rel)); lines.push(''); }
  lines.push('## Языки','',fmtTable(st.langs),'');
  lines.push('## Последние изменения',''); for(const e of recent) lines.push('- `'+new Date(e.mtimeMs).toISOString().slice(0,10)+'` '+linkFor(noteRelFor(project.name,e.rel), e.rel)); lines.push('');
  lines.push('## Дерево',''); lines.push(...renderTree(tree,project,0,[])); lines.push('');
  lines.push('> Файл сгенерирован. Правки — в `Team/`, не здесь.','');
  return lines.join('\n');
}

function renderProjectStructure(project, entries, syncedAt){
  const tree=buildTree(entries); const p=projectPaths(project.name);
  const lines=['---','project: '+yq(project.name),'synced: '+yq(syncedAt),'generated: true','---','','# '+project.name+' — структура','',
    'Назад: '+linkFor(p.index,'обзор проекта'),'','Полное дерево файлов со ссылками и размерами.',''];
  const dirs=[...tree.dirs.entries()].sort((a,b)=>a[0].localeCompare(b[0]));
  for(const [name,child] of dirs){ lines.push('## '+name+'/',''); lines.push(...renderTree(child,project,0,[])); lines.push(''); }
  if(tree.files.length){ lines.push('## Корень',''); for(const f of [...tree.files].sort((a,b)=>a.rel.localeCompare(b.rel))) lines.push('- '+linkFor(noteRelFor(project.name,f.rel), f.rel)+' · '+humanBytes(f.size)); lines.push(''); }
  lines.push('> Файл сгенерирован.','');
  return lines.join('\n');
}

async function writeNote(vault, rel, content){ const abs=path.join(vault,rel); await fsp.mkdir(path.dirname(abs),{recursive:true}); await fsp.writeFile(abs, content); }

async function cleanupOldNotes(vault, project, oldRels, newRels){
  let deleted=0; const keep=new Set([...newRels].map(rel=>noteRelFor(project.name,rel)));
  for(const rel of oldRels){ if(newRels.has(rel)) continue; const n=noteRelFor(project.name,rel); const abs=path.join(vault,n); try{ await fsp.unlink(abs); deleted++; await removeEmptyDirs(vault, path.dirname(abs)); }catch{} }
  return deleted;
}
async function removeEmptyDirs(root, dir){ try{ while(dir.startsWith(root) && dir!==root){ const ents=await fsp.readdir(dir); if(ents.length) break; await fsp.rmdir(dir); dir=path.dirname(dir); } }catch{} }

async function ensureTeamFiles(vault, project){
  const p=projectPaths(project.name); const created=[];
  const files={ 'Status.md':['# '+project.name+' — статус','','> Пишите здесь этап, прогресс и следующее. Агент читает этот файл, чтобы понять, на каком вы этапе.','','## Этап','- [ ] ','','## Сделано','','## Дальше','','## Риски / блокеры',''].join('\n'),
    'Tasks.md':['# '+project.name+' — задачи','','## Открытые','- [ ] ','','## В работе','','## Готово',''].join('\n'),
    'Decisions.md':['# '+project.name+' — решения','','> ADR-подобные записи: дата, решение, причина.','','## '+new Date().toISOString().slice(0,10),'- ',''].join('\n') };
  for(const [name,body] of Object.entries(files)){ const abs=path.join(vault,p.team,name); if(!fs.existsSync(abs)){ await fsp.mkdir(path.dirname(abs),{recursive:true}); await fsp.writeFile(abs,body); created.push(name); } }
  return created;
}

async function loadState(vault){ try{ return JSON.parse(await fsp.readFile(path.join(vault,'_meta/sync-state.json'),'utf8')); }catch{ return { version:1, lastSync:null, projects:{} }; } }
async function saveState(vault, state){ await fsp.mkdir(path.join(vault,'_meta'),{recursive:true}); await fsp.writeFile(path.join(vault,'_meta/sync-state.json'), JSON.stringify(state,null,2)+'\n'); }

function renderHome(cfg, state, projectsStats){ const lines=['---','generated: true','---','','# Командный vault','','Obsidian-зеркало проектов для команды. Обновляется командой `obsidian sync`.','', 'Последняя синхронизация: `'+(state.lastSync||'ещё не было')+'`','', '## Проекты','','| Проект | Файлов | Строк | Обновлён | Статус |','|---|---:|---:|---|---|']; for(const p of projectsStats){ const s=state.projects[p.name]?.syncedAt||'—'; lines.push('| '+linkFor('Projects/'+sanitizeSeg(p.name)+'/_Index.md',p.name)+' | '+p.files+' | '+p.lines+' | '+s.slice(0,16).replace('T',' ')+' | '+linkFor('Projects/'+sanitizeSeg(p.name)+'/Team/Status.md','Team status')+' |'); } lines.push('','## Как пользоваться','','- Обзор проекта: `Projects/<name>/_Index.md`','- Структура: `Projects/<name>/Structure.md`','- Статус/задачи/решения: `Projects/<name>/Team/`','- Обновить: `obsidian sync`','','> Сгенерированные файлы перезаписываются. Правьте `Team/`.',''); return lines.join('\n'); }

async function cmdSync(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args); await fsp.mkdir(vault,{recursive:true});
  const state=await loadState(vault); const syncedAt=nowIso(); const summary={ ok:true, vault, syncedAt, projects:[] }; const stats=[]; const force=!!args.force||!!args.full||state.rendererVersion!==2;
  for(const project of cfg.projects){
    if(args.project && args.project!==project.name) continue;
    const entries=await scanProject(project,cfg.sync); const contents=new Map();
    for(const e of entries){ const c=await readTextFile(e.abs); if(c!=null) contents.set(e.rel,c); }
    const prev=state.projects[project.name]?.files||{}; const files={}; let written=0, skipped=0; let bytes=0;
    for(const e of entries){ const c=contents.get(e.rel); if(c==null) continue; bytes+=c.length; const h=shortHash(c); files[e.rel]=h;
      const note=noteRelFor(project.name,e.rel); if(!force && prev[e.rel]===h && fs.existsSync(path.join(vault,note))) { skipped++; continue; }
      await writeNote(vault,note,renderFileNote(project,e,c)); written++;
    }
    const deleted=await cleanupOldNotes(vault,project,Object.keys(prev),new Set(Object.keys(files)));
    await writeNote(vault,projectPaths(project.name).index,renderProjectIndex(project,entries.filter(e=>contents.has(e.rel)),contents,state,syncedAt));
    await writeNote(vault,projectPaths(project.name).structure,renderProjectStructure(project,entries.filter(e=>contents.has(e.rel)),syncedAt));
    const team=await ensureTeamFiles(vault,project);
    state.projects[project.name]={ files, syncedAt };
    const st=statsFor(entries.filter(e=>contents.has(e.rel)),contents);
    stats.push({name:project.name, files:entries.filter(e=>contents.has(e.rel)).length, lines:st.totalLines, langs:st.langs});
    summary.projects.push({name:project.name, files:entries.filter(e=>contents.has(e.rel)).length, written, skipped, deleted, teamCreated:team});
  }
  state.lastSync=syncedAt; state.rendererVersion=2; await saveState(vault,state);
  await writeNote(vault,'Home.md',renderHome(cfg,state,stats));
  await fsp.mkdir(path.join(vault,'_meta'),{recursive:true});
  await fsp.appendFile(path.join(vault,'_meta/sync.log'), syncedAt+' '+JSON.stringify(summary.projects)+'\n');
  if(args.json) console.log(JSON.stringify(summary,null,2)); else { console.log('Vault: '+vault); for(const p of summary.projects) console.log('- '+p.name+': файлов '+p.files+', записано '+p.written+', пропущено '+p.skipped+', удалено '+p.deleted); console.log('Готово: '+syncedAt); }
}

async function cmdStatus(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args); const state=await loadState(vault);
  const out={ ok:true, tool:TOOL_VERSION, vault, exists:fs.existsSync(vault), config:CONFIG_PATH, lastSync:state.lastSync, projects:[], git:null };
  for(const project of cfg.projects){ const entries=await scanProject(project,cfg.sync); const langs={}; for(const e of entries){ const l=langOf(e.rel); langs[l]=(langs[l]||0)+1; }
    const teamStatus=path.join(vault,projectPaths(project.name).team,'Status.md');
    out.projects.push({ name:project.name, path:expand(project.path), files:entries.length, languages:langs, syncedAt:state.projects[project.name]?.syncedAt||null, statusNote:teamStatus, statusNoteExists:fs.existsSync(teamStatus) });
  }
  if(fs.existsSync(path.join(vault,'.git'))){ try{ const branch=execFileSync('git',['branch','--show-current'],{cwd:vault,encoding:'utf8'}).trim(); const dirty=execFileSync('git',['status','--porcelain'],{cwd:vault,encoding:'utf8'}).trim().split('\n').filter(Boolean).length; const remote=execFileSync('git',['remote','-v'],{cwd:vault,encoding:'utf8'}).trim(); out.git={ branch, dirtyFiles:dirty, remote: remote||null }; }catch(e){ out.git={ error:String(e.message||e) }; } }
  if(args.json) console.log(JSON.stringify(out,null,2)); else { console.log('Vault: '+out.vault+' ('+(out.exists?'есть':'нет')+')'); console.log('Последняя синхронизация: '+(out.lastSync||'никогда')); for(const p of out.projects) console.log('- '+p.name+': '+p.files+' файлов, sync '+(p.syncedAt||'—')); if(out.git) console.log('Git: '+out.git.branch+', изменённых файлов: '+(out.git.dirtyFiles??'?')); }
}

async function cmdCreate(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args); await fsp.mkdir(vault,{recursive:true});
  for(const d of ['Projects','_meta','_templates']) await fsp.mkdir(path.join(vault,d),{recursive:true});
  const readme=path.join(vault,'README.md');
  if(!fs.existsSync(readme)) await fsp.writeFile(readme,['# Obsidian vault: проекты команды','','Этот vault генерируется утилитой `obsidian` из локальных проектов.','','- `Home.md` — обзор','- `Projects/<name>/_Index.md` — обзор проекта','- `Projects/<name>/Structure.md` — структура','- `Projects/<name>/Team/` — статус, задачи, решения (правится вручную)','- `_meta/sync-state.json` — состояние синхронизации','','## Команды','```sh','obsidian sync            # обновить заметки из проектов','obsidian status --json   # состояние vault и проектов','obsidian project add NAME /path/to/project','obsidian git-sync        # закоммитить и запушить (если есть remote)','```','','## Облако / команда','1. `git init` уже выполнен; добавьте remote: `git remote add origin <URL>`','2. `git push -u origin main`','3. Коллеги клонируют vault и открывают его в Obsidian.',''].join('\n'));
  const gi=path.join(vault,'.gitignore'); if(!fs.existsSync(gi)) await fsp.writeFile(gi,['.obsidian/workspace.json','.obsidian/workspace-mobile.json','.obsidian/cache','.obsidian/plugins/*/data.json','.trash/','_meta/sync.log',''].join('\n'));
  if(!fs.existsSync(path.join(vault,'.git'))){ try{ execFileSync('git',['init','-q'],{cwd:vault}); execFileSync('git',['add','-A'],{cwd:vault}); try{ execFileSync('git',['-c','user.name=obsidian-tools','-c','user.email=tools@local','commit','-q','-m','vault: init'],{cwd:vault}); }catch{} }catch(e){ console.error('git init пропущен: '+e.message); } }
  if(vault!==expand(cfg.vault)){ cfg.vault=vault; await saveConfig(cfg); }
  console.log('Vault готов: '+vault);
}

async function cmdProject(args){
  const cfg=await ensureConfig(); const sub=args._[1];
  if(sub==='add'){ const name=args._[2]; const p=args._[3]||args.path; if(!name||!p){ console.error('usage: obsidian project add NAME /path'); process.exit(1); } const abs=expand(p); if(!fs.existsSync(abs)){ console.error('нет такой папки: '+abs); process.exit(1); } cfg.projects=cfg.projects.filter(x=>x.name!==name); cfg.projects.push({name, path:abs, description: args.description||''}); await saveConfig(cfg); console.log('Проект добавлен: '+name+' -> '+abs); return; }
  if(sub==='remove'){ const name=args._[2]; cfg.projects=cfg.projects.filter(x=>x.name!==name); await saveConfig(cfg); console.log('Удалён: '+name); return; }
  console.log('Проекты:'); for(const p of cfg.projects) console.log('- '+p.name+': '+expand(p.path)); console.log('Vault: '+expand(cfg.vault));
}

function gitRun(vault,args){ return execFileSync('git',args,{cwd:vault,encoding:'utf8'}); }
async function cmdGitSync(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args); if(!fs.existsSync(path.join(vault,'.git'))){ console.error('vault не git-репозиторий; выполните obsidian create'); process.exit(1); }
  const msg=args.message||args.m||('vault: sync '+new Date().toISOString().slice(0,16));
  try{ gitRun(vault,['add','-A']); const st=gitRun(vault,['status','--porcelain']).trim(); if(st) gitRun(vault,['-c','user.name=obsidian-tools','-c','user.email=tools@local','commit','-q','-m',msg]); else console.log('Нет изменений для коммита.'); }catch(e){ console.error('commit: '+e.message); }
  let remote=''; try{ remote=gitRun(vault,['remote','-v']).trim(); }catch{}
  if(remote){ try{ gitRun(vault,['pull','--rebase','--autostash']); }catch(e){ console.error('pull: '+e.message); } try{ gitRun(vault,['push']); console.log('Запушено.'); }catch(e){ console.error('push: '+e.message); } } else console.log('Remote не настроен. Добавьте: git remote add origin <URL> && git push -u origin main');
}

async function cmdDoctor(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args);
  const checks=[]; const add=(name,ok,extra='')=>checks.push({name,ok,extra});
  add('config', fs.existsSync(CONFIG_PATH), CONFIG_PATH); add('vault', fs.existsSync(vault), vault); add('git', fs.existsSync(path.join(vault,'.git'))); add('projects', cfg.projects.length>0, cfg.projects.length+' проектов');
  const bin=[path.join(HOME,'Applications/obsidian/root/opt/Obsidian/obsidian'),'/opt/Obsidian/obsidian']; add('obsidian app', bin.some(p=>fs.existsSync(p)), bin.find(p=>fs.existsSync(p))||'не найден');
  for(const c of checks) console.log((c.ok?'✅':'❌')+' '+c.name+(c.extra?' — '+c.extra:''));
}

async function cmdOpen(args){
  const cfg=await ensureConfig(); const vault=vaultOf(cfg,args); const bin=path.join(HOME,'Applications/obsidian/root/opt/Obsidian/obsidian');
  const exe=fs.existsSync(bin)?bin:'/opt/Obsidian/obsidian'; if(!fs.existsSync(exe)){ console.error('Obsidian не найден'); process.exit(1); }
  const child=spawn(exe,['--no-sandbox',vault],{detached:true,stdio:'ignore'}); child.unref(); console.log('Obsidian запущен с vault: '+vault);
}

async function main(){
  const argv=process.argv.slice(2); const args=parseArgs(argv); const cmd=args._[0]||'help';
  switch(cmd){
    case 'sync': await cmdSync(args); break;
    case 'status': await cmdStatus(args); break;
    case 'create': case 'init': await cmdCreate(args); break;
    case 'project': await cmdProject(args); break;
    case 'git-sync': await cmdGitSync(args); break;
    case 'doctor': await cmdDoctor(args); break;
    case 'open': await cmdOpen(args); break;
    case 'path': { const cfg=await ensureConfig(); console.log(expand(cfg.vault)); break; }
    case 'version': case '--version': console.log(TOOL_VERSION); break;
    default: console.log('obsidian-tools '+TOOL_VERSION+'\n\nКоманды:\n  sync [--project NAME] [--json]   обновить vault из проектов\n  status [--json]                   состояние vault/проектов/git\n  create [--vault PATH]             создать vault + git init\n  project add NAME PATH             добавить проект\n  project remove NAME               убрать проект\n  project list                      список проектов\n  git-sync [--message MSG]          commit + pull + push\n  open                              открыть Obsidian с vault\n  doctor                            самопроверка\n  path | version');
  }
}
main().catch(e=>{ console.error('obsidian: '+e.stack||e.message||e); process.exit(1); });
