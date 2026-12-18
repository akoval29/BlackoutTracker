import fs from 'node:fs/promises';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
const root = 'D:/projects - work/BlackoutTracker';
const out = `${root}/outputs/notification-review-20261207`;
const registry = JSON.parse(await fs.readFile(`${root}/assets/audio/registry.json`, 'utf8'));
const config = JSON.parse(await fs.readFile(`${root}/assets/audio/scenarios.json`, 'utf8'));
const review = JSON.parse(await fs.readFile(`${root}/docs/notification-review/notifications-ua-edit.json`, 'utf8'));
const groups = {common:'Вступ',power:'Графік відключень',alert:'Тривоги',instruction:'Поради під час тривоги',threat:'Загрози',activity:'Повітряна активність',data:'Доступність даних',app:'Програма',audio:'Налаштування звуку',network:'Інтернет'};
const labels = ['Початок повітряної тривоги','Червоний рівень','Жовтий рівень','Підвищення до червоного рівня','Зміна на жовтий рівень','Тривога в частині області','Тривога в районі','Тривога у громаді','Нові загрози під час тривоги','Тривога при запуску','Відбій тривоги','Зняття попередження'];
const fragments = [];
const scenarios = [];
function add(list,id,kind,text){list.push({id,kind,text});}
for(const [id,v] of Object.entries(registry.fragments)) add(fragments,id,groups[id.split('.')[1]]??'Тривоги',v.translations.ua.text);
for(const [id,v] of Object.entries(registry.messages)) {
  if(v.translations.ua.path) add(fragments,id,groups[v.category]??'Повідомлення',v.translations.ua.text);
  if(id==='common.attention') continue;
  const text = v.fragmentIds ? v.fragmentIds.map(f=>registry.fragments[f].translations.ua.text).join(' ') : v.translations.ua.text;
  add(scenarios,id,`${groups[v.category]??'Повідомлення'} · повідомлення`, `[Обраний вступ] ${text}`);
}
config.scenarios.forEach((s,i)=>add(scenarios,`scenario:${s.id}`,labels[i],s.sequence.map(p=>p.slot?'[Нові підтверджені загрози]':p.fragmentId==='v2.common.attention'?'[Обраний вступ]':registry.fragments[p.fragmentId].translations.ua.text).join(' ')));
for(const n of review.newNotifications){add(fragments,n.id,'Інтернет · заплановано',n.audioText);add(scenarios,`draft:${n.id}`,'Інтернет · заплановано',`[Обраний вступ] ${n.audioText}`);}
const wb=Workbook.create();
for(const [name,rows,title] of [['Фрагменти',fragments,'Українські тексти для озвучення'],['Сценарії',scenarios,'Повні тексти звукових повідомлень']]){
 const sh=wb.worksheets.add(name), last=rows.length+9;
 sh.showGridLines=false;
 sh.getRange(`A1:E${last}`).format.font={name:'Helvetica Neue',size:10};
 sh.getRange(`A1:E${last}`).format.verticalAlignment='center';
 sh.getRange('A:A').format.columnWidth=2.83203125;
 for(const [c,w] of [['B',7],['C',29],['D',65],['E',65]])sh.getRange(`${c}:${c}`).format.columnWidth=w;
 sh.getRange('B2').values=[[title]];
 sh.getRange('B2:E2').format.font={name:'Helvetica Neue',size:14};
 sh.getRange('B2:E2').format.borders={bottom:{style:'thin',color:'#8EAAA5'}};
 sh.getRange('B2:E2').format.rowHeight=22;
 sh.getRange('B3').values=[[name]];
 sh.getRange('B5').values=[['Редагуйте жовтий стовпець «Ваш варіант». Номери та порядок рядків залиште без змін.']];
 sh.getRange('B6').values=[[name==='Фрагменти'?'Один рядок — один голосовий запис. Наприкінці додано два заплановані повідомлення про інтернет.':'[Обраний вступ] — звук, «Увага!» або нічого, залежно від налаштувань користувача.']];
 sh.getRange('B7').values=[[name==='Фрагменти'?'Тексти взято з чинного реєстру. Правки на двох аркушах незалежні — узгодимо їх після редагування.':'[Нові підтверджені загрози] — до трьох відповідних фрагментів; за відсутності загроз блок пропускається.']];
 sh.getRange('B8').values=[[name==='Фрагменти'?'Файл для узгодження текстів; редагування поки не змінює програму чи аудіозаписи.':'Спочатку — повідомлення реєстру, далі — сценарії тривог зі змінними загрозами, наприкінці — інтернет.']];
 sh.getRange('B5:E8').format.rowHeight=16;
 sh.getRange('B9:E9').values=[['№','Група / призначення','Поточний текст','Ваш варіант']];
 sh.getRange('B9:E9').format={fill:'#F2F2F2',font:{name:'Helvetica Neue',size:10,bold:true},rowHeight:20};
 sh.getRange(`B10:E${last}`).values=rows.map((r,i)=>[i+1,r.kind,r.text,r.text]);
 sh.getRange(`B10:E${last}`).format.wrapText=true;
 sh.getRange(`E10:E${last}`).format.fill='#FFF2CC';
 sh.getRange(`B10:B${last}`).format.horizontalAlignment='center';
 for(let i=10;i<=last;i++){sh.getRange(`B${i}:E${i}`).format.autofitRows();}
 sh.freezePanes.freezeRows(9);
}
wb.recalculate();
await fs.writeFile(`${out}/row-map.json`,JSON.stringify({fragments,scenarios},null,2));
await (await SpreadsheetFile.exportXlsx(wb)).save(`${out}/Українські тексти сповіщень.xlsx`);
for(const name of ['Фрагменти','Сценарії']){
 const blob=await wb.render({sheetName:name,range:'A1:E17',scale:1,format:'png'});
 await fs.writeFile(`${out}/${name}.png`,new Uint8Array(await blob.arrayBuffer()));
}
console.log(JSON.stringify({fragments:fragments.length,scenarios:scenarios.length}));
