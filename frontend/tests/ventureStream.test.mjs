import test from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { pathToFileURL } from 'node:url';
import { fileURLToPath } from 'node:url';
const bundle = await build({entryPoints:[fileURLToPath(new URL('../src/api/venture.ts', import.meta.url))], bundle:true, write:false, format:'esm', platform:'node'});
const {analyzeVentureIdea, VentureApiError} = await import('data:text/javascript;base64,' + Buffer.from(bundle.outputFiles[0].text).toString('base64'));
globalThis.window = {setTimeout, clearTimeout};
const payload = {idea_text:'Bán đồ handmade',capital_vnd:3000000,client_request_id:'current'};
function frame(event) { return 'data: ' + JSON.stringify(event) + '\n\n'; }
function stream(frames, split=7) {
  const bytes = new TextEncoder().encode(frames);
  return new Response(new ReadableStream({start(c){for(let i=0;i<bytes.length;i+=split)c.enqueue(bytes.slice(i,i+split));c.close();}}), {headers:{'Content-Type':'text/event-stream'}});
}

test('one fetch, split UTF-8 SSE, stale request events ignored, result IDs retained', async () => {
  const original = globalThis.fetch;
  let calls=0; const seen=[];
  globalThis.fetch = async (_, options) => {
    calls++;
    assert.equal(options.headers.Accept,'text/event-stream');
    return stream(frame({type:'progress', request_id:'old',step:'intake',state:'completed'}) +
      frame({type:'progress', request_id:'current',step:'research',state:'running',reason:'Thị trường'}) +
      frame({type:'result',request_id:'old',report:{bad:true}}) +
      frame({type:'result',request_id:'current',report:{verdict:'CAUTION_MICRO_TEST'},conversation_id:'c1',analysis_id:'a1'}));
  };
  try {const result=await analyzeVentureIdea(payload,{onProgress:e=>seen.push(e)});assert.equal(calls,1);assert.equal(seen.length,1);assert.equal(seen[0].reason,'Thị trường');assert.equal(result.analysisId,'a1');assert.equal(result.report.verdict,'CAUTION_MICRO_TEST');}
  finally {globalThis.fetch=original;}
});

test('JSON compatibility and no duplicate retry', async () => {
  const original=globalThis.fetch;let calls=0;
  globalThis.fetch=async()=>{calls++;return Response.json({schema_version:1},{headers:{'X-Venture-Analysis-Id':'old'}});};
  try {assert.equal((await analyzeVentureIdea(payload)).analysisId,'old');assert.equal(calls,1);}
  finally {globalThis.fetch=original;}
});

test('server error and truncated stream reject without returning a report', async () => {
  const original=globalThis.fetch;
  try {
    globalThis.fetch=async()=>stream(frame({type:'error',request_id:'current',status:504,message:'Hết thời gian'}));
    await assert.rejects(analyzeVentureIdea(payload),e=>e instanceof VentureApiError && e.status===504);
    globalThis.fetch=async()=>stream(frame({type:'progress',request_id:'current',step:'intake',state:'running'}));
    await assert.rejects(analyzeVentureIdea(payload),/gián đoạn/);
  } finally {globalThis.fetch=original;}
});

test('timeout covers reading the body, and stop waiting aborts the client', async () => {
  const original=globalThis.fetch;
  globalThis.fetch=async(_,options)=>new Response(new ReadableStream({start(controller){options.signal.addEventListener('abort',()=>controller.error(new DOMException('aborted','AbortError')));}}),{headers:{'Content-Type':'text/event-stream'}});
  try {
    await assert.rejects(analyzeVentureIdea(payload,{timeoutMs:15}),e=>e instanceof VentureApiError && e.status===504);
    const controller=new AbortController();
    const waiting=analyzeVentureIdea(payload,{signal:controller.signal});
    setTimeout(()=>controller.abort(),10);
    await assert.rejects(waiting,e=>e.name==='AbortError');
  } finally {globalThis.fetch=original;}
});
