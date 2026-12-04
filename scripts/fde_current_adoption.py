"""Exact Current-field repair child of the existing application tools entry.

The application selects a pinned original5 plan, actually fetches original4's message,
and passes that tool return in memory. This child alone is not source authentication.
No market renderer, cloud write, scheduler, H modification or release is implemented.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,base64,copy,hashlib,importlib.util,json,os,sys,traceback
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
_TRACE={'enabled':False,'reads':set(),'writes':set()}
def _audit_reads(event,args):
 if _TRACE['enabled']and event=='open'and isinstance(args[0],(str,bytes,os.PathLike)):
  path=os.path.abspath(os.fsdecode(args[0]));mode=args[1];flags=args[2]
  writing=(isinstance(mode,str)and any(c in mode for c in 'wax+'))or(isinstance(flags,int)and bool(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)))
  _TRACE['writes'if writing else'reads'].add(path)
sys.addaudithook(_audit_reads)
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def ref(p):
 p=Path(p).resolve();b=p.read_bytes();return dict(path=str(p),sha256=hashlib.sha256(b).hexdigest(),bytes=len(b))
def require(ok,code):
 if not ok:raise ValueError(code)
def verify(r):
 a=ref(r['path']);require(a['sha256']==r['sha256']and a['bytes']==r['bytes'],'PINNED_FILE_CHANGED');return a
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def read_checked(r):
 raw=Path(r['path']).read_bytes();require(hashlib.sha256(raw).hexdigest()==r['sha256']and len(raw)==r['bytes'],'PINNED_JSON_BYTES_CHANGED');return json.loads(raw)
def pointer(doc,p):
 require(p.startswith('/'),'JSON_POINTER_REQUIRED');tokens=[x.replace('~1','/').replace('~0','~')for x in p[1:].split('/')];cur=doc
 for k in tokens[:-1]:cur=cur[int(k)]if isinstance(cur,list)else cur[k]
 return cur,tokens[-1]
def patch_document(doc,changes):
 out=copy.deepcopy(doc);seen=[]
 for c in changes:
  path=c['json_pointer'];require(path not in seen,'DUPLICATE_PATCH_POINTER');seen.append(path);parent,key=pointer(out,path)
  if isinstance(parent,list):require(c.get('before_exists',True)is True and parent[int(key)]==c['before'],'PATCH_LIST_BEFORE_MISMATCH');parent[int(key)]=c['after']
  else:
   require((key in parent)==c.get('before_exists',True),'PATCH_EXISTENCE_MISMATCH')
   if key in parent:require(parent[key]==c['before'],'PATCH_VALUE_BEFORE_MISMATCH')
   parent[key]=c['after']
 return out
def encoded(doc):return(json.dumps(doc,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def load_module(name,path):
 sp=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(sp);sys.modules[name]=m;sp.loader.exec_module(m);return m

LEGACY_PURPOSE='EXACT_CURRENT_FIELD_REPAIR'
RESEARCH_PURPOSE='EXACT_READONLY_RESEARCH_CONTEXT'
RESEARCH_POINTERS={
 '/management_controls/'+k for k in ('active_work_id','allowed_task_types','task_type','purpose','allowed_actions','authority_path','authority_sha256','accepted_at','fde_delivery_guard')}
RESEARCH_FLAGS={'formal_release':False,'formal_products':False,'PDF':False,'cloud_write':False,'fixed_entry_change':False,'Boone_write':False,'schedule_change':False,'trading':False,'new_connection':False,'new_paid_service':False,'fees':0}

def research_scope(p,registry):
 scope=read_checked(p['context_scope']);narrow=read_checked(p['context_narrowing'])
 require(scope.get('schema')=='V7_FDE_RESEARCH_CONTEXT_BRANCH_AND_EXACT_INTAKE_SCOPE_V1','RESEARCH_SCOPE_SCHEMA_INVALID')
 require(narrow.get('schema')=='V7_FDE_SCOPE12_NARROWING_NO_NEW_PERMISSION_V1','RESEARCH_NARROWING_REQUIRED')
 require(narrow['supersedes_only']['parent']==p['context_scope'],'RESEARCH_PARENT_SCOPE_MISMATCH')
 require(scope['parent_work_id']==p['task_id'],'RESEARCH_PARENT_TASK_MISMATCH')
 cfg=scope['candidate_engineering_authorized_now']
 require(cfg['purpose']==RESEARCH_PURPOSE and set(cfg['allowed_current_pointers'])==RESEARCH_POINTERS,'RESEARCH_SIGNED_POINTER_SCOPE_MISMATCH')
 require(cfg['next_task_type']=='READONLY_RESEARCH_PREPARATION' and narrow['allowed_task_types_after']==['READONLY_RESEARCH_PREPARATION'],'RESEARCH_SINGLE_TASK_TYPE_REQUIRED')
 mapping=registry.get('current_adapter_allowed_pointers_by_purpose',{})
 require(set(mapping)=={LEGACY_PURPOSE,RESEARCH_PURPOSE} and mapping[LEGACY_PURPOSE]==registry['current_adapter_allowed_pointers'] and set(mapping[RESEARCH_PURPOSE])==RESEARCH_POINTERS,'PURPOSE_ISOLATED_REGISTRY_REQUIRED')
 require(p.get('requested_actions')==['SET_READONLY_RESEARCH_CONTEXT'],'RESEARCH_CONTEXT_ACTION_ONLY')
 require(p.get('research_scope_flags')==RESEARCH_FLAGS and all(p.get(k)==v and type(p.get(k)) is type(v) for k,v in RESEARCH_FLAGS.items()),'RESEARCH_NO_PRODUCTION_OR_EXTERNAL_WRITE_REQUIRED')
 require(p['requested_delivery_use']=='EXACT_READONLY_RESEARCH_CONTEXT_ONLY','RESEARCH_DELIVERY_USE_MISMATCH')
 return scope,narrow

def research_context_values(p,scope,narrow):
 cfg=scope['candidate_engineering_authorized_now'];materials=scope['research_scope_after_context_actual_adoption']
 # These are pinned controller-authored scope statements, never text keyword gates.
 return dict(active_work_id=scope['next_work_id'],allowed_task_types=narrow['allowed_task_types_after'],task_type=cfg['next_task_type'],purpose=cfg['purpose_after'],allowed_actions=[materials[k] for k in ('time_basis','market_materials','account_materials','goal_reference','official_materials','intake','draft')],authority_path=p['context_scope']['path'],authority_sha256=p['context_scope']['sha256'],accepted_at=datetime.fromisoformat(narrow['created_at_UTC']).astimezone(timezone.utc).isoformat())

def research_module_registration(old,registry,registry_ref,scope_ref,narrow_ref):
 # Scope13 permits only fingerprint leaves and this exact scope/coverage replacement.
 out=copy.deepcopy(old);out['registry']['sha256']=registry_ref['sha256'];out['registry']['bytes']=registry_ref['bytes']
 writer=next(x for x in registry['modules'] if Path(x['path']).name=='fde_current_adoption.py')
 out['writer']['sha256']=writer['sha256'];out['writer']['bytes']=writer['bytes']
 out['controller_scope']={'authority':scope_ref,'narrowing':narrow_ref}
 out['covered_use']=old['covered_use']+'; EXACT_READONLY_RESEARCH_CONTEXT only, no reports, PDF, cloud or schedule'
 return out

def verify_research_after(p,scope,narrow,registry,old,new):
 expected=copy.deepcopy(old);expected['management_controls'].update(research_context_values(p,scope,narrow))
 expected['management_controls']['fde_delivery_guard']=research_module_registration(old['management_controls']['fde_delivery_guard'],registry,p['module_registry'],p['context_scope'],p['context_narrowing'])
 require(new==expected,'RESEARCH_EXACT_AFTER_SCOPE_OR_MODULE_INTERNALS_MISMATCH')
 mc=new['management_controls'];mod=mc['fde_delivery_guard']
 require(mc['product_production_paused'] is True and new['resume_trial_authorized_now'] is False and new['formal_release'] is False and new['system_acceptance'] is False,'RESEARCH_PRODUCT_PAUSE_REQUIRED')
 require(mod['formal_product_production_enabled'] is False and mod['cloud_write_enabled'] is False and mod['platform_hard_gate'] is False,'RESEARCH_MODULE_BOUNDARY_CHANGED')
 require(new['current_governance_identity']==old['current_governance_identity'] and new['budget']==old['budget'] and new['research_budget_control']==old['research_budget_control'],'RESEARCH_R07_OR_BUDGET_CHANGED')

def load_plan(plan_path,expected_sha):
 raw=Path(plan_path).read_bytes();r=dict(path=str(Path(plan_path).resolve()),sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw));require(r['sha256']==expected_sha,'CONTROLLER_PLAN_SHA_MISMATCH');p=json.loads(raw)
 require(p.get('schema')=='V7_FDE_EXACT_LOCAL_APPROVAL_V2'and p.get('active')is True,'EXACT_CONTROLLER_PLAN_REQUIRED')
 require(p.get('entry_mode')in {'FORMAL','ISOLATED_TEST'},'ENTRY_MODE_INVALID');require(p.get('purpose')in {LEGACY_PURPOSE,RESEARCH_PURPOSE},'WRITER_PURPOSE_NOT_SUPPORTED')
 require(Path(p['module_root']).resolve()==ROOT,'APPROVED_MODULE_LOCATION_MISMATCH');require(Path(p['module_registry']['path']).resolve()==ROOT/'fde_delivery_guard_current.json','REGISTRY_LOCATION_MISMATCH')
 registry=read_checked(p['module_registry']);require(registry.get('schema')=='V7_FDE_GUARD_MODULE_REGISTRY_V2','REGISTRY_SCHEMA_INVALID')
 for obj in registry['modules']:
  verify(obj);require(Path(obj['path']).resolve().parent==ROOT,'REGISTRY_MODULE_OUTSIDE_ROOT')
 require(any(Path(x['path']).name==Path(__file__).name and x['sha256']==ref(__file__)['sha256']for x in registry['modules']),'ACTUAL_CHILD_CODE_NOT_REGISTERED')
 guard_ref=next(x for x in registry['modules']if Path(x['path']).name=='fde_delivery_guard.py');guard=load_module('fde_active_guard_v2',guard_ref['path'])
 research=research_scope(p,registry) if p['purpose']==RESEARCH_PURPOSE else None
 initial_current=read_checked(p['allowed_mutations'][0]['before'])
 budget_mutex=Path(initial_current['research_budget_control']['usage_observation_store']['directory']).resolve()/'.budget_observation.lock'
 verify(p['original_H']);h=load_module('fde_unchanged_original_H',p['original_H']['path'])
 _TRACE['reads'].clear();_TRACE['writes'].clear();_TRACE['enabled']=True
 try:
  native=h.load_run(p['required_closed_native_dir']);require(native['phase']=='S5_ACCEPTANCE_PENDING','CURRENT_MUTATION_REQUIRES_REAL_CLOSED_NATIVE_S5');h.verify_live_current(native);begin=read_checked(native['begin_snapshot'])
 finally:_TRACE['enabled']=False
 # Unchanged H lines25-68 create/release this exact registered mutex as part of
 # checking its existing cumulative budget. It is synchronization, not data/target
 # publication. No arbitrary filename/keyword exemption, lock repair or deletion.
 require(_TRACE['writes'].issubset({str(budget_mutex)}),'NATIVE_READBACK_UNEXPECTED_DATA_WRITE')
 require(not budget_mutex.exists(),'NATIVE_BUDGET_MUTEX_NOT_RELEASED')
 native_read_refs=[ref(x)for x in sorted(_TRACE['reads'])if Path(x).is_file()]
 require(begin['request']['work_id']==p['task_id'],'NATIVE_TASK_SCOPE_MISMATCH');native_ref=ref(Path(p['required_closed_native_dir'])/'run_record.json')
 require([str(Path(x).resolve())for x in begin['original_sources']]==[str(Path(x).resolve())for x in p['current_source_paths']],'CANONICAL_CURRENT_SOURCE_PAIR_MISMATCH')
 require(len(p['allowed_mutations'])==len(p['field_patches'])==2,'EXACT_TWO_CURRENT_MUTATIONS_REQUIRED')
 documents=[];source_files=[]
 for i,(op,patch)in enumerate(zip(p['allowed_mutations'],p['field_patches'])):
  require(op['operation']=='REPLACE_EXISTING_BYTES'and op['boundary']=='DELIVER_LOCAL','CURRENT_OPERATION_INVALID');verify(op['before']);verify(op['approved_after'])
  require(str(Path(patch['target_path']).resolve())==str(Path(op['before']['path']).resolve()),'PATCH_TARGET_MISMATCH')
  require(op['before']['sha256']==begin['input_snapshots'][i]['sha256'],'CURRENT_BEFORE_NOT_NATIVE_SOURCE_BYTES')
  if p['entry_mode']=='FORMAL':require(str(Path(op['before']['path']).resolve())==str(Path(p['current_source_paths'][i]).resolve()),'FORMAL_CANONICAL_CURRENT_TARGET_REQUIRED')
  else:
   isolated=Path(p['isolated_root']).resolve();require(Path(op['before']['path']).resolve().is_relative_to(isolated),'TEST_TARGET_OUTSIDE_ISOLATION');require(str(Path(op['before']['path']).resolve())not in [str(Path(x).resolve())for x in p['current_source_paths']],'TEST_MUST_NOT_TARGET_REAL_CURRENT')
  allowed_pointers=RESEARCH_POINTERS if research else set(registry['current_adapter_allowed_pointers'])
  require({x['json_pointer']for x in patch['changes']}==allowed_pointers,'PATCH_SCOPE_NOT_REGISTERED_EXACT_CURRENT_FIELDS')
  old=read_checked(op['before']);new=patch_document(old,patch['changes']);raw=Path(op['approved_after']['path']).read_bytes();require(hashlib.sha256(raw).hexdigest()==op['approved_after']['sha256']and len(raw)==op['approved_after']['bytes'],'AFTER_IMAGE_REF_CHANGED');require(raw==encoded(new),'AFTER_IMAGE_NOT_EXACT_SIGNED_JSON_PATCH');require(b'\xef\xbf\xbd'not in raw,'UTF8_REPLACEMENT_BYTES')
  if research:verify_research_after(p,*research,registry,old,new)
  require(old['current_governance_identity']==new['current_governance_identity'],'R07_IDENTITY_MUST_NOT_CHANGE');require(new['management_controls']['product_production_paused']is True,'PRODUCT_PAUSE_MUST_REMAIN');documents.append(new);source_files.extend([op['before'],op['approved_after']])
 require(h.check_current_contract(*documents)==[],'CURRENT_ALIAS_OR_BUDGET_CONTRACT_FAILED')
 verify(p['annex_actual_ref'])
 for doc in documents:
  q=doc
  for k in p['annex_pointer'].split('/')[1:]:q=q[int(k)]if isinstance(q,list)else q[k]
  require(q['sha256']==p['annex_actual_ref']['sha256']and q['bytes']==p['annex_actual_ref']['bytes'],'ANNEX_AFTER_REFERENCE_NOT_ACTUAL_BYTES')
 status=read_checked(p['allowed_mutations'][0]['before']);mc=status['management_controls'];require(mc['active_work_id']==p['task_id'],'CURRENT_WORK_CONTEXT_MISMATCH');verify(status['current_governance_identity'])
 context_refs=[p['context_scope'],p['context_narrowing']] if research else []
 explicit_runtime=[p['original_H'],native['begin_snapshot'],native_ref,*native_read_refs,*context_refs]
 runtime_by_path={str(Path(x['path']).resolve()):x for x in explicit_runtime};runtime=list(runtime_by_path.values())
 nodes=[{'id':'current-before-'+str(i),'kind':'CURRENT_BEFORE','file':op['before']}for i,op in enumerate(p['allowed_mutations'])]+[{'id':'current-after-'+str(i),'kind':'FINAL','file':op['approved_after']}for i,op in enumerate(p['allowed_mutations'])]+[{'id':'annex','kind':'RULE_REFERENCE','file':p['annex_actual_ref']},{'id':'native-S5','kind':'LIFECYCLE','file':native_ref}]+[{'id':'helper-read-'+str(i),'kind':'ACTUAL_HELPER_READ_DEPENDENCY','file':r}for i,r in enumerate(runtime)]
 edges=[{'from':'current-after-'+str(i),'to':dep,'requirement_id':'exact_current_patch'}for i in range(2)for dep in ['current-before-'+str(i),'annex','native-S5',*[n['id']for n in nodes if n['kind']=='ACTUAL_HELPER_READ_DEPENDENCY']]]
 policy=dict(deployment_mode='APPROVED_EXACT_LOCAL',deployment_approval=r,task_id=p['task_id'],run_id=p['run_id'],product_kind='CURRENT_REFERENCE_AND_MODULE_REGISTRATION',data_period='NO_NEW_MARKET_DATA',required_user_decisions=['仅落实已批准附页真实指纹与最小守卫登记，不改变投资规则/产品/预算'],allowed_delivery_uses=[p['requested_delivery_use']],allowed_boundaries=['DELIVER_LOCAL'],direct_authority=p['direct_human_authority'],authority_status=p['allowed_mutations'][0]['before'],target_version=p['allowed_mutations'][1]['before'],expected_target_version=p['allowed_mutations'][1]['before']['sha256'],effective_rule_refs=[status['current_governance_identity'],p['continuation_scope']],approved_text_manifest={'nodes':[],'edges':[]},required_text_node_ids=[],approved_manifest={'nodes':nodes,'edges':edges},required_node_ids=[n['id']for n in nodes],allowed_mutations=p['allowed_mutations'],independent_reviewer_thread=mc['independent_reviewer_thread'],controller_thread=mc['controller_thread'],requirements={'TEXT':[],'FINAL':['exact_current_patch','R07_budget_and_pause_preserved','registered_module_scope_and_IO_results']},test_hooks_allowed=False,render_output_root=p['audit_root'],journal_root=p['journal_root'],runtime_code_refs=[*registry['modules'],p['module_registry'],*runtime])
 request={k:policy[k]for k in ['task_id','run_id','product_kind','data_period']};request.update(requested_delivery_use=p['requested_delivery_use'],operation_ids=[x['operation_id']for x in p['allowed_mutations']],manifest=policy['approved_manifest'])
 allowed_root=Path(os.path.commonpath([str(Path(x['before']['path']).resolve().parent)for x in p['allowed_mutations']]))
 if research:
  policy['product_kind']='READONLY_RESEARCH_CONTEXT_ONLY';request['product_kind']=policy['product_kind']
  policy['required_user_decisions']=['Only scope12/13 exact read-only research context; original5 text author, product pause retained']
  policy['effective_rule_refs'].extend(context_refs)
  policy['requirements']['FINAL']=['exact_readonly_research_context','R07_budget_and_pause_preserved','purpose_isolation_and_module_internal_whitelist','real_source_and_IO_results']
 gate=guard.Gate(policy,None,allowed_root,approved_plan_ref=r);gate._scope(request,'DELIVER_LOCAL');return p,r,guard,gate,request
def persist(path,value,root):
 p=Path(path).resolve();require(p.is_relative_to(Path(root).resolve()),'AUDIT_OUTPUT_OUTSIDE_APPROVED_ROOT');require(not p.exists(),'AUDIT_OUTPUT_ALREADY_EXISTS');p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb')as f:f.write(encoded(value));f.flush();os.fsync(f.fileno())
 return ref(p)
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['prepare','consume']);ap.add_argument('--plan',required=True);ap.add_argument('--plan-sha256',required=True);ap.add_argument('--tool-response-b64');ap.add_argument('--output',required=True);args=ap.parse_args();plan,plan_ref,guard,gate,request=load_plan(args.plan,args.plan_sha256);binding=gate.binding(request)
 prepared=dict(schema='V7_FDE_CURRENT_PREPARED_V2',status='PREPARED_REQUIRES_REAL_ORIGINAL4_FINAL',task_id=plan['task_id'],run_id=plan['run_id'],binding_sha256=binding,stage='FINAL',requested_delivery_use=request['requested_delivery_use'],required_reviewer_thread=gate.policy['independent_reviewer_thread'],plan=plan_ref,module_registry=plan['module_registry'],policy=gate.policy,request=request,formal_current_mutation_performed=False)
 if args.action=='prepare':result=prepared;exitcode=0
 else:
  require(args.tool_response_b64 is not None,'LIVE_APP_TOOL_RESPONSE_REQUIRED');observed=json.loads(base64.b64decode(args.tool_response_b64,validate=True).decode('utf-8'));require(observed.get('thread',{}).get('id')==prepared['required_reviewer_thread'],'ACTUAL_TOOL_WRONG_REVIEW_THREAD');matches=[]
  for t in observed.get('turns',[]):
   for m in t.get('items',[]):
    if m.get('type')!='agentMessage'or m.get('phase')!='final_answer':continue
    try:x=json.loads(m['text'])
    except (ValueError,KeyError):continue
    if x.get('schema')=='V7_FDE_REVIEW_TRANSPORT_V1'and x.get('binding_sha256')==binding:matches.append(m['id'])
  require(len(matches)==1,'NO_UNIQUE_ORIGINAL4_MESSAGE_FOR_EXACT_BINDING');gate.review_source=guard.AppThreadReviews(lambda **kw:observed);mutation=gate.commit_local(request,guard.ReviewSelector(prepared['required_reviewer_thread'],matches[0]));result=dict(schema='V7_FDE_CURRENT_APPLICATION_RESULT_V2',at_UTC=datetime.now(timezone.utc).isoformat(),prepared=prepared,mutation=mutation,actual_tool_messages=observed,source_boundary='Only the application entry itself supplies its live read_thread result; direct caller JSON/CLI is NOT independently authenticated',entry_mode=plan['entry_mode'],formal_release=False);exitcode=0 if mutation['status']=='APPLIED'else(3 if mutation['status']=='PRECHECK_REJECTED'else 4)
 try:audit=persist(args.output,result,plan['audit_root'])
 except Exception as e:
  print(json.dumps(dict(schema='V7_FDE_CURRENT_AUDIT_FAILURE_V2',status='AUDIT_PERSIST_FAILED_DO_NOT_ADOPT_FROM_EXIT_ALONE',actual_mutation=result.get('mutation'),error_type=type(e).__name__,error=str(e)),ensure_ascii=False));return 5
 print(json.dumps(dict(result=audit,status=result.get('status',result.get('mutation',{}).get('status')),task_id=prepared['task_id'],run_id=prepared['run_id'],binding_sha256=binding,required_reviewer_thread=prepared['required_reviewer_thread'],stage='FINAL',requested_delivery_use=prepared['requested_delivery_use']),ensure_ascii=False));return exitcode
if __name__=='__main__':
 try:raise SystemExit(main())
 except Exception as e:
  # load_plan/receipt-source validation has not entered the target writer.
  print(json.dumps(dict(schema='V7_FDE_CURRENT_PRECHECK_ERROR_V2',status='PRECHECK_REJECTED',guard_target_write_attempted=False,error_type=type(e).__name__,error=str(e),traceback=traceback.format_exc()),ensure_ascii=False));raise SystemExit(3)
