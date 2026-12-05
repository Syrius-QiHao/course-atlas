/* Export only this trusted local course's assembled legacy data. Never reads PDF/PPT/Word. */
const fs=require('fs'),path=require('path'),vm=require('vm');
const outIndex=process.argv.indexOf('--out');
if(outIndex<0||!process.argv[outIndex+1])throw new Error('Usage: node scripts/export_legacy_regional.cjs --out PRIVATE_WORK/legacy.json');
const repo=path.resolve(__dirname,'../../regional-anatomy-class');
const generated=path.join(repo,'generated/standard-v1');
const base=fs.existsSync(path.join(generated,'data.js'))?generated:repo;
const context={window:{}};vm.createContext(context);
for(const file of ['data.js','study-index.js','study-questions.js','study-notes.js'])vm.runInContext(fs.readFileSync(path.join(base,file),'utf8'),context,{filename:file,timeout:10000});
const out=path.resolve(process.argv[outIndex+1]);
if(fs.existsSync(out))throw new Error('Output already exists; choose a new private export path');
fs.mkdirSync(path.dirname(out),{recursive:true});fs.writeFileSync(out,JSON.stringify(context.window.STUDY_DATA,null,2)+'\n');
console.log(JSON.stringify({exported:true,questions:context.window.STUDY_DATA.questions.length,out,localOnly:true}));
