// Existing functions.exec application entry; no new service, account or renderer.
// `spec` is selected from original5's exact signed instruction, not a product request.
// Child/CLI alone is NOT message authentication. Direct same-user tools remain outside.
async function executeFDECurrent(tools, spec, emit) {
 const keys=Object.keys(spec).sort().join(",");
 if(keys!==["auditRoot","moduleRoot","planRef"].sort().join(","))throw Error("UNSUPPORTED_ENTRY_SPEC_FIELDS");
 if(!spec.planRef||typeof spec.planRef.sha256!=="string"||!/^[0-9a-f]{64}$/i.test(spec.planRef.sha256))throw Error("EXACT_CONTROLLER_PLAN_REF_REQUIRED");
 const q=x=>"'"+String(x).replaceAll("'","''")+"'";
 const py="C:/Users/localhost/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe";
 const child=spec.moduleRoot+"/fde_current_adoption.py",stamp=String(Date.now());
 const cmd=(action,extra,out)=>"& "+q(py)+" -B -X utf8 "+q(child)+" "+action+" --plan "+q(spec.planRef.path)+" --plan-sha256 "+q(spec.planRef.sha256)+" --output "+q(out)+extra;
 const run=async(action,extra,out)=>await tools.exec_command({cmd:cmd(action,extra,out),sandbox_permissions:"require_escalated",justification:"仅执行原5准确计划中两Current指定字段或批准隔离副本的受核本地守卫步骤；真实原4消息由本应用入口读取。保留备份和恢复结果，不改其他对象、权限、调度或云。",max_output_tokens:2400});
 const prepared=await run("prepare","",spec.auditRoot+"/prepare_"+stamp+".json");
 if(prepared.exit_code!==0){emit({status:"PRECHECK_REJECTED_BEFORE_REVIEW_FETCH",child:prepared});return;}
 const prep=JSON.parse(prepared.output.trim());
 const raw=await tools.mcp__codex_app__read_thread({threadId:prep.required_reviewer_thread,turnLimit:1,maxOutputCharsPerItem:12000,includeOutputs:false});
 if(raw.isError)throw Error("ACTUAL_READ_THREAD_FAILED_NO_WRITE");
 const page=JSON.parse(raw.content.find(x=>x.type==="text").text);
 const observed={schemaVersion:page.schemaVersion,thread:{id:page.thread.id},turns:page.turns.map(t=>({id:t.id,status:t.status,items:t.items.filter(m=>m.type==="agentMessage")}))};
 if(observed.thread.id!==prep.required_reviewer_thread)throw Error("ACTUAL_TOOL_REVIEW_THREAD_MISMATCH");
 // Original message bodies/IDs/phases are passed unchanged. No caller export is read.
 emit({actual_read_thread_observation:observed,prepared_binding:prep.binding_sha256,source:"THIS_EXEC_CALLED_THE_TOOL",application_layer_only:true});
 function base64Utf8(s){const bytes=[];for(const c of s){const n=c.codePointAt(0);if(n<128)bytes.push(n);else if(n<2048)bytes.push(192|(n>>6),128|(n&63));else if(n<65536)bytes.push(224|(n>>12),128|((n>>6)&63),128|(n&63));else bytes.push(240|(n>>18),128|((n>>12)&63),128|((n>>6)&63),128|(n&63));}const a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";let out="";for(let i=0;i<bytes.length;i+=3){const n=(bytes[i]<<16)|((bytes[i+1]||0)<<8)|(bytes[i+2]||0);out+=a[(n>>18)&63]+a[(n>>12)&63]+(i+1<bytes.length?a[(n>>6)&63]:"=")+(i+2<bytes.length?a[n&63]:"=");}return out;}
 const encoded=base64Utf8(JSON.stringify(observed));if(encoded.length>22000)throw Error("ACTUAL_TOOL_RESPONSE_TOO_LARGE_FAIL_CLOSED");
 const applied=await run("consume"," --tool-response-b64 "+q(encoded),spec.auditRoot+"/mutation_"+stamp+".json");
 emit({actual_child_result:applied,interpretation:"Only structured APPLIED may proceed to independent readback. PRECHECK_REJECTED, WRITE_FAILED_RESTORED and WRITE_FAILED_UNRESOLVED are distinct; nonzero is not proof of no prior writes.",formal_release:false});
}
