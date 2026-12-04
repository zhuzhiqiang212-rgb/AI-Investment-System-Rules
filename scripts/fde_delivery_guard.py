"""Candidate mutation guard, not a report producer or a platform security boundary.

No CLI accepts a caller-written PASS or exported conversation as authentication.
The application must supply the actual read_thread tool client, outside request data.
The same OS user can change this code/provider or use an unrelated writer: NOT prevented.
"""
from __future__ import annotations
import contextlib,ctypes,hashlib,json,os,re
from pathlib import Path
from dataclasses import dataclass
from typing import Callable

class Denied(ValueError):pass
def require(ok,code):
 if not ok:raise Denied(code)
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def file_ref(path):
 p=Path(path).resolve();b=p.read_bytes();return {'path':str(p),'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
def normal(path):return os.path.normcase(str(Path(path).resolve(strict=True)))
def verify_ref(ref):
 require(isinstance(ref,dict)and set(ref)>={'path','sha256','bytes'},'FILE_REF_REQUIRED')
 a=file_ref(ref['path']);require(a['sha256']==ref['sha256']and a['bytes']==ref['bytes'],'FILE_IDENTITY_CHANGED');return a
def _read_json_checked(ref):
 require(isinstance(ref,dict)and set(ref)>={'path','sha256','bytes'},'PINNED_JSON_REF_REQUIRED')
 raw=Path(ref['path']).read_bytes()
 require(hashlib.sha256(raw).hexdigest()==ref['sha256']and len(raw)==ref['bytes'],'PINNED_JSON_BYTES_CHANGED')
 try:return json.loads(raw)
 except (UnicodeDecodeError,ValueError):raise Denied('PINNED_JSON_INVALID')

def decode_tool(result):
 require(isinstance(result,dict)and not result.get('isError'),'THREAD_TOOL_ERROR')
 if 'content'in result:
  texts=[x['text']for x in result['content']if x.get('type')=='text'];require(len(texts)==1,'THREAD_TOOL_RESPONSE_AMBIGUOUS');result=json.loads(texts[0])
 return result

@dataclass(frozen=True)
class ReviewSelector:
 thread_id:str
 message_id:str

class AppThreadReviews:
 """Use a live application tool callback; no local export/file/cache fallback.

 Authenticity depends on the application binding this callback to its real tool.
 Injecting a fabricated callback in a same-user Python process is outside this layer.
 """
 def __init__(self,read_thread:Callable):self._read_thread=read_thread
 def fetch(self,selector:ReviewSelector):
  raw=decode_tool(self._read_thread(threadId=selector.thread_id))
  require(raw.get('thread',{}).get('id')==selector.thread_id,'WRONG_ACTUAL_REVIEW_THREAD')
  messages=[(t,m)for t in raw.get('turns',[])for m in t.get('items',[])if m.get('id')==selector.message_id and m.get('type')=='agentMessage'and m.get('phase')=='final_answer']
  require(len(messages)==1,'EXACT_FINAL_REVIEW_MESSAGE_NOT_FOUND')
  turn,message=messages[0]
  require(turn.get('status')=='completed','REVIEW_TURN_NOT_COMPLETE')
  # Exact structured body only, never PASS/name/keyword matching against free text.
  try:transport=json.loads(message['text'])
  except (ValueError,KeyError):raise Denied('REVIEW_MESSAGE_NOT_STRUCTURED_RECEIPT')
  require(transport.get('schema')=='V7_FDE_REVIEW_TRANSPORT_V1','NOT_A_DELIVERY_REVIEW_MESSAGE')
  ref=transport.get('receipt_ref');doc=_read_json_checked(ref)
  require(doc.get('schema')=='V7_FDE_REVIEW_V1','REVIEW_SCHEMA_INVALID')
  require(doc.get('binding_sha256')==transport.get('binding_sha256'),'REVIEW_TRANSPORT_BINDING_MISMATCH')
  return doc,{'thread_id':selector.thread_id,'turn_id':turn['id'],'message_id':message['id'],'receipt':ref,'authentication_scope':'REAL_APP_TOOL_CALLBACK_REQUIRED_NOT_LOCAL_EXPORT'}

class WindowsPinnedFiles:
 """Hold existing files with FILE_SHARE_READ only until mutation readback completes.

 Blocks ordinary concurrent writes/deletes to these handles on Windows. Does not
 protect editable policy/code, the application tool, all ancestor paths, or cloud.
 """
 def __init__(self,rows):self.rows=rows;self.handles={}
 def __enter__(self):
  require(os.name=='nt','WINDOWS_HANDLE_LOCK_NOT_AVAILABLE_NO_UNSAFE_FALLBACK')
  import msvcrt
  api=ctypes.WinDLL('kernel32',use_last_error=True);create=api.CreateFileW
  create.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p];create.restype=ctypes.c_void_p
  try:
   for path,row in sorted(self.rows.items()):
    mode=0x80000000|(0x40000000 if row['write']else 0);handle=create(str(Path(path)),mode,1,None,3,0,None)
    require(handle!=ctypes.c_void_p(-1).value,'PIN_OPEN_OR_SHARING_DENIED:'+str(ctypes.get_last_error()))
    try:fd=msvcrt.open_osfhandle(handle,os.O_BINARY|(os.O_RDWR if row['write']else os.O_RDONLY))
    except Exception:
     api.CloseHandle.argtypes=[ctypes.c_void_p];api.CloseHandle(handle);raise
    f=os.fdopen(fd,'r+b'if row['write']else'rb');self.handles[path]=f
    self.check(path)
   return self
  except Exception:self.__exit__(None,None,None);raise
 def check(self,path):
  f=self.handles[path];f.seek(0);data=f.read();r=self.rows[path]['ref'];require(hashlib.sha256(data).hexdigest()==r['sha256']and len(data)==r['bytes'],'PINNED_FILE_IDENTITY_CHANGED');return data
 def __exit__(self,*args):
  for f in self.handles.values():f.close()
  self.handles.clear()

class _GuardCore:
 """Policy and review client are trusted deployment inputs, never request fields.

 The first candidate deliberately supports only isolated existing-file replacement.
 New files, actual cloud updates and arbitrary callbacks fail closed/not implemented.
 """
 def __init__(self,policy,review_source:AppThreadReviews,isolated_root):
  self.policy=json.loads(canonical(policy));self.review_source=review_source;self.root=Path(isolated_root).resolve(strict=True)
  require(self.policy.get('deployment_mode')=='ISOLATED_CANDIDATE','FORMAL_DEPLOYMENT_NOT_AUTHORIZED_BY_THIS_CANDIDATE')
 def binding(self,request,boundary='DELIVER_LOCAL'):
  if boundary in {'BATCH_RENDER','RESEARCH_PREVIEW'}:
   # TEXT approval precedes rendering: bind existing text/rules/materials and
   # declared future scope, never nonexistent PDF bytes or future target revision.
   p=self.policy
   stage_policy={k:p[k]for k in ['task_id','run_id','product_kind','data_period','required_user_decisions','allowed_delivery_uses','direct_authority','authority_status','effective_rule_refs','independent_reviewer_thread','approved_text_manifest','required_text_node_ids','render_output_root']}
   stage_policy['requirements']=p['requirements']['TEXT']
   stage_policy['production_scope']=[{'operation_id':x['operation_id'],'boundary':x['boundary'],'operation':x['operation'],'target':os.path.normcase(str(Path(x['before']['path']).resolve(strict=False))),'planned_payload_path':os.path.normcase(str(Path(x['approved_after']['path']).resolve(strict=False)))}for x in p['allowed_mutations']]
   return digest({'stage':'TEXT','policy':stage_policy,'request':request})
  return digest({'stage':'FINAL','policy':self.policy,'request':request})
 def _scope(self,request,boundary):
  p=self.policy
  allowed={'task_id','run_id','product_kind','data_period','requested_delivery_use','operation_ids','manifest'}
  require(isinstance(request,dict)and set(request)==allowed,'CALLER_FIELDS_NOT_ALLOWED')
  for k in ['task_id','run_id','product_kind','data_period']:require(request[k]==p[k],'CONTEXT_MISMATCH:'+k)
  require(bool(p.get('required_user_decisions')),'USER_GOAL_REQUIRED')
  require(request['requested_delivery_use']in p['allowed_delivery_uses'],'DELIVERY_USE_NOT_AUTHORIZED')
  require(boundary in {'RESEARCH_PREVIEW','BATCH_RENDER','DELIVER_LOCAL','FIXED_ENTRY','CLOUD_ORIGINAL'},'UNKNOWN_BOUNDARY')
  require(boundary in p['allowed_boundaries'],'BOUNDARY_NOT_AUTHORIZED')
  require(request['operation_ids']==[x['operation_id']for x in p['allowed_mutations']],'EXACT_BATCH_SCOPE_REQUIRED')
  require(len(set(request['operation_ids']))==len(request['operation_ids']),'DUPLICATE_OPERATION')
  # Caller cannot omit nodes/edges or reclassify a dependency as an unrelated branch.
  text_only=boundary in {'RESEARCH_PREVIEW','BATCH_RENDER'}
  expected_manifest=p['approved_text_manifest']if text_only else p['approved_manifest']
  require(request['manifest']==expected_manifest,'DEPENDENCY_MANIFEST_NOT_APPROVED')
  nodes=request['manifest']['nodes'];ids=[x['id']for x in nodes];require(len(set(ids))==len(ids),'DUPLICATE_DEPENDENCY_ID')
  require(set(p['required_text_node_ids']if text_only else p['required_node_ids']).issubset(ids),'REQUIRED_DEPENDENCY_MISSING')
  for edge in request['manifest']['edges']:require(edge['from']in ids and edge['to']in ids,'INVALID_DEPENDENCY_EDGE')
  paths=[]
  for op in p['allowed_mutations']:
   require(op['operation']=='REPLACE_EXISTING_BYTES','OPERATION_NOT_IMPLEMENTED_IN_CANDIDATE')
   require(boundary==op['boundary']or boundary in {'RESEARCH_PREVIEW','BATCH_RENDER'},'MUTATION_BOUNDARY_MISMATCH')
   path=Path(op['before']['path']);require(not path.is_symlink(),'SYMLINK_TARGET_DENIED')
   resolved=path.resolve(strict=not text_only);require(resolved.is_relative_to(self.root),'TARGET_OUTSIDE_ISOLATED_ROOT')
   paths.append(os.path.normcase(str(resolved)))
  require(len(set(paths))==len(paths),'DUPLICATE_CANONICAL_TARGET')
  return p
 def _rows(self,boundary='DELIVER_LOCAL'):
  p=self.policy;rows={}
  def add(r,write=False):
   path=normal(r['path'])
   if path in rows:require(rows[path]['ref']['sha256']==r['sha256']and rows[path]['ref']['bytes']==r['bytes'],'CONFLICTING_FILE_IDENTITIES');rows[path]['write']|=write
   else:rows[path]={'ref':r,'write':write}
  text_only=boundary in {'BATCH_RENDER','RESEARCH_PREVIEW'}
  add(p['direct_authority']);add(p['authority_status'])
  if not text_only:add(p['target_version'])
  for r in p['effective_rule_refs']:add(r)
  for node in (p['approved_text_manifest']if text_only else p['approved_manifest'])['nodes']:add(node['file'])
  if not text_only:
   for op in p['allowed_mutations']:add(op['before'],True);add(op['approved_after'])
  return rows
 def _review(self,request,boundary,selector):
  require(selector is not None,'AUTHENTICATED_REVIEW_REQUIRED')
  require(selector.thread_id==self.policy['independent_reviewer_thread'],'REVIEWER_NOT_CURRENT_ROLE')
  doc,origin=self.review_source.fetch(selector)
  require(doc.get('task_id')==request['task_id']and doc.get('run_id')==request['run_id'],'REVIEW_WRONG_TASK_OR_RUN')
  require(doc.get('binding_sha256')==self.binding(request,boundary),'REVIEW_NOT_FOR_EXACT_BINDING')
  require(doc.get('requested_delivery_use')==request['requested_delivery_use'],'REVIEW_WRONG_DELIVERY_USE')
  stage='TEXT'if boundary=='BATCH_RENDER'else'FINAL';require(doc.get('stage')==stage,'REVIEW_WRONG_STAGE')
  require(doc.get('outcome')=='ALLOW_FOR_EXACT_USE','INDEPENDENT_REVIEW_DENIED_OR_NOT_REVIEWED')
  require(doc.get('dependency_manifest_complete')is True,'DEPENDENCY_COMPLETENESS_NOT_REVIEWED')
  require(isinstance(doc.get('blocking_findings'),list)and not doc['blocking_findings'],'BLOCKING_FINDINGS_OPEN')
  required=self.policy['requirements'][stage];sem=doc.get('semantic_rows',[]);require(isinstance(sem,list),'SEMANTIC_ROWS_REQUIRED')
  require(len({x.get('requirement_id')for x in sem})==len(sem),'DUPLICATE_REQUIREMENT_VERDICT')
  byid={x['requirement_id']:x for x in sem}
  for req in required:
   row=byid.get(req);require(row is not None,'REQUIREMENT_NOT_REVIEWED:'+req)
   require(row.get('applicability')=='APPLIES'and row.get('verdict')=='PASS','REQUIREMENT_NOT_PASS:'+req)
   require(isinstance(row.get('locations'),list)and bool(row['locations']),'READ_LOCATION_REQUIRED:'+req)
  require(isinstance(doc.get('reader_assessment'),dict)and doc['reader_assessment'].get('actual_read')is True,'ACTUAL_READING_NOT_RECORDED')
  return origin
 def assert_renderer_inputs(self,request,actual_inputs,output_dir):
  """Bind the existing producer's ACTUAL arguments, not a parallel caller manifest."""
  self._scope(request,'BATCH_RENDER')
  require(Path(output_dir).resolve(strict=False)==Path(self.policy['render_output_root']).resolve(strict=False),'RENDER_OUTPUT_SCOPE_MISMATCH')
  approved={normal(n['file']['path']):(n['file']['sha256'],n['file']['bytes'])for n in self.policy['approved_text_manifest']['nodes']}
  for r in actual_inputs:
   actual=verify_ref(r);require(approved.get(normal(actual['path']))==(actual['sha256'],actual['bytes']),'ACTUAL_RENDER_INPUT_NOT_REVIEWED')
 def assert_local_mutations(self,request,actual_mutations):
  """Bind an existing adoption entry's actual before/after path list before commit."""
  self._scope(request,'DELIVER_LOCAL')
  def clean(row):return {'target':normal(row['before']['path']),'before_sha256':row['before']['sha256'],'before_bytes':row['before']['bytes'],'after':verify_ref(row['approved_after'])}
  require([clean(x)for x in actual_mutations]==[clean(x)for x in self.policy['allowed_mutations']],'ACTUAL_ADOPTION_MUTATIONS_NOT_APPROVED')
 def _rows_with_receipt(self,boundary,origin):
  rows=self._rows(boundary)
  require(isinstance(origin,dict)and isinstance(origin.get('receipt'),dict),'ACTUAL_ORIGIN_RECEIPT_REFERENCE_REQUIRED')
  receipt=origin['receipt'];path=normal(receipt['path'])
  if path in rows:
   require(not rows[path]['write'],'REVIEW_RECEIPT_CANNOT_BE_MUTATION_TARGET')
   require(rows[path]['ref']['sha256']==receipt['sha256']and rows[path]['ref']['bytes']==receipt['bytes'],'REVIEW_RECEIPT_REFERENCE_CONFLICT')
  else:rows[path]={'ref':receipt,'write':False}
  return rows
 def _check_live_status(self,pinned,boundary='DELIVER_LOCAL'):
  p=self.policy
  status=json.loads(pinned.check(normal(p['authority_status']['path'])));require(status.get('active')is True and status.get('revoked')is False,'AUTHORITY_INACTIVE_OR_REVOKED')
  if boundary not in {'BATCH_RENDER','RESEARCH_PREVIEW'}:
   version=json.loads(pinned.check(normal(p['target_version']['path'])));require(version.get('version')==p['expected_target_version'],'TARGET_VERSION_CHANGED')
 @contextlib.contextmanager
 def before_batch_render(self,request,selector:ReviewSelector):
  """Place around the EXISTING producer; this method does not produce a report."""
  self._scope(request,'BATCH_RENDER');origin=self._review(request,'BATCH_RENDER',selector)
  rows=self._rows_with_receipt('BATCH_RENDER',origin)
  # Rendering must create isolated candidates, never overwrite the delivery targets.
  for row in rows.values():row['write']=False
  with WindowsPinnedFiles(rows)as pinned:
   self._check_live_status(pinned,'BATCH_RENDER')
   yield {'status':'TEXT_REVIEW_VALID_FOR_EXACT_BINDING','review_origin':origin,'business_semantics_judged_by':'independent reviewer, not this program'}
 def preview(self,request):
  # Research is not made dependent on an unrelated full-account/whole-history packet.
  self._scope(request,'RESEARCH_PREVIEW')
  with WindowsPinnedFiles(self._rows('RESEARCH_PREVIEW'))as pinned:self._check_live_status(pinned,'RESEARCH_PREVIEW')
  return {'status':'RESEARCH_PREVIEW_ONLY','formal_mutation_authorized':False}
 def commit_local(self,request,selector:ReviewSelector,before_pinned_write_probe=None):
  p=self._scope(request,'DELIVER_LOCAL');origin=self._review(request,'DELIVER_LOCAL',selector)
  # After fetching the real review, revalidate and pin EVERY related input and target
  # before the first write. Mixed unauthorized batches never reach this block.
  rows=self._rows_with_receipt('DELIVER_LOCAL',origin);written=[]
  with WindowsPinnedFiles(rows)as pinned:
   for path in rows:pinned.check(path)
   self._check_live_status(pinned)
   payloads=[pinned.check(normal(x['approved_after']['path']))for x in p['allowed_mutations']]
   if before_pinned_write_probe is not None:
    require(p.get('test_hooks_allowed')is True,'TEST_HOOK_NOT_ALLOWED');before_pinned_write_probe()
   for path in rows:pinned.check(path)
   # There is no cross-file atomic publication guarantee. All checks complete before
   # writes; an OS/I/O failure during writing may leave partial writes and is reported.
   try:
    for op,raw in zip(p['allowed_mutations'],payloads):
     path=normal(op['before']['path']);f=pinned.handles[path];f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno());f.seek(0);actual=f.read();require(actual==raw,'WRITE_READBACK_MISMATCH');written.append({'operation_id':op['operation_id'],'path':path,'sha256':hashlib.sha256(actual).hexdigest(),'bytes':len(actual)})
   except Exception as e:raise Denied('WRITE_ERROR_POSSIBLE_PARTIAL_COMMIT:'+json.dumps({'written':written,'error':repr(e)},ensure_ascii=False))from e
  return {'status':'ISOLATED_ACTUAL_FILES_WRITTEN','written':written,'review_origin':origin,'platform_hard_gate':False,'cross_file_atomic_visibility':False}

def mutation_boundary_not_installed(route):
 """Explicit failure for routes that this first candidate cannot honestly execute."""
 raise Denied('ROUTE_NOT_INSTALLED_OR_INDEPENDENTLY_TESTED:'+route)


# Appended to the frozen core with its Gate renamed _GuardCore. Never edits V1.
import uuid
from datetime import datetime,timezone

class Gate(_GuardCore):
 """V2: structured precheck/apply/recovery states; no atomicity/crash guarantee.

 Formal exact-local mode requires an additional pinned controller plan supplied by
 the trusted application bootstrap, exact mutations, and real original4 consumption.
 A mode flag alone is never sufficient. The same OS user can still bypass this code.
 """
 def __init__(self,policy,review_source,allowed_root,approved_plan_ref=None):
  original=json.loads(canonical(policy));mode=original.get('deployment_mode')
  require(mode in {'ISOLATED_CANDIDATE','APPROVED_EXACT_LOCAL'},'DEPLOYMENT_MODE_NOT_SUPPORTED')
  if mode=='APPROVED_EXACT_LOCAL':
   require(approved_plan_ref is not None,'PINNED_CONTROLLER_PLAN_REQUIRED')
   a=_read_json_checked(approved_plan_ref)
   require(a.get('schema')=='V7_FDE_EXACT_LOCAL_APPROVAL_V2'and a.get('active')is True,'EXACT_LOCAL_APPROVAL_INVALID')
   require(original.get('deployment_approval')==approved_plan_ref,'APPROVAL_NOT_BOUND_IN_POLICY')
   for key in ['task_id','run_id','allowed_mutations','journal_root']:require(a.get(key)==original.get(key),'CONTROLLER_PLAN_MISMATCH:'+key)
   require(a.get('requested_delivery_use')in original['allowed_delivery_uses'],'APPROVAL_USE_MISMATCH')
   require(a.get('require_independent_review')is True,'INDEPENDENT_REVIEW_CANNOT_BE_DISABLED')
   require(all(a.get(k)is False for k in ['formal_release','cloud_write','trading','new_connection']),'FORMAL_LOCAL_SCOPE_ONLY')
   require(type(a.get('fees'))is int and a['fees']==0,'NO_NEW_FEES')
  shadow=json.loads(canonical(original));shadow['deployment_mode']='ISOLATED_CANDIDATE';super().__init__(shadow,review_source,allowed_root);self.policy=original
  self.journal_root=Path(original.get('journal_root',str(self.root/'.fde_journal'))).resolve(strict=False)
  if mode=='ISOLATED_CANDIDATE':require(self.journal_root.is_relative_to(self.root),'ISOLATED_JOURNAL_OUTSIDE_ROOT')
 def _check_live_status(self,pinned,boundary='DELIVER_LOCAL'):
  if self.policy['deployment_mode']!='APPROVED_EXACT_LOCAL':return super()._check_live_status(pinned,boundary)
  p=self.policy;state=json.loads(pinned.check(normal(p['authority_status']['path'])));mc=state.get('management_controls',{})
  require(mc.get('active_work_id')==p['task_id'],'CURRENT_TASK_AUTHORITY_CHANGED')
  require(mc.get('controller_thread')==p['controller_thread'],'CURRENT_CONTROLLER_CHANGED')
  require(mc.get('independent_reviewer_thread')==p['independent_reviewer_thread'],'CURRENT_REVIEWER_CHANGED')
  require(mc.get('product_production_paused')is True,'CURRENT_PRODUCT_PAUSE_MUST_REMAIN')
  if boundary not in {'BATCH_RENDER','RESEARCH_PREVIEW'}:
   pinned.check(normal(p['target_version']['path']));require(p['expected_target_version']==p['target_version']['sha256'],'CURRENT_VERSION_BINDING_INVALID')
 def binding(self,request,boundary='DELIVER_LOCAL'):
  return digest({'core_binding':super().binding(request,boundary),'deployment_mode':self.policy['deployment_mode'],'deployment_approval':self.policy.get('deployment_approval'),'runtime_code_refs':self.policy.get('runtime_code_refs',[]),'journal_root':str(self.journal_root)})
 def _rows(self,boundary='DELIVER_LOCAL'):
  rows=super()._rows(boundary)
  for ref in [*self.policy.get('runtime_code_refs',[]),*([self.policy['deployment_approval']]if self.policy.get('deployment_approval')else[])]:
   path=normal(ref['path'])
   if path in rows:require(rows[path]['ref']['sha256']==ref['sha256']and rows[path]['ref']['bytes']==ref['bytes'],'RUNTIME_REFERENCE_CONFLICT')
   else:rows[path]={'ref':ref,'write':False}
  return rows
 def _target_snapshot(self):
  result=[]
  for op in self.policy.get('allowed_mutations',[]):
   row={'operation_id':op.get('operation_id'),'path':op.get('before',{}).get('path')}
   try:
    path=Path(row['path']).resolve(strict=True);require(path.is_relative_to(self.root),'SNAPSHOT_OUTSIDE_APPROVED_ROOT');row['actual']=file_ref(path);row['read_error']=None
   except Exception as e:row['actual']=None;row['read_error']={'type':type(e).__name__,'message':str(e)}
   result.append(row)
  return result
 def _write_fd(self,f,raw,operation_id,phase):
  """Actual write primitive. Fault tests override this method, not request fields."""
  f.seek(0);f.write(raw);f.truncate();f.flush();os.fsync(f.fileno())
 def _persist_admission(self,admitted):
  self.journal_root.mkdir(parents=True,exist_ok=True)
  attempt=self.journal_root/uuid.uuid4().hex[:16];attempt.mkdir(exist_ok=False);refs=[]
  for i,(op,raw)in enumerate(admitted):
   path=attempt/(str(i)+'.admitted_before.bin')
   with path.open('xb')as f:f.write(raw);f.flush();os.fsync(f.fileno())
   r=file_ref(path);require(r['sha256']==op['before']['sha256']and r['bytes']==op['before']['bytes'],'ADMISSION_BACKUP_READBACK_FAILED');refs.append({'operation_id':op['operation_id'],'original_target':op['before'],'backup':r})
  manifest=attempt/'admission.json'
  with manifest.open('xb')as f:f.write(canonical({'schema':'V7_FDE_ADMISSION_BYTES_V2','at_UTC':datetime.now(timezone.utc).isoformat(),'objects':refs}));f.flush();os.fsync(f.fileno())
  return {'manifest':file_ref(manifest),'objects':refs}
 def commit_local(self,request,selector,before_pinned_write_probe=None):
  entry=self._target_snapshot();write_started=False;objects=[];admission=None;origin=None;error=None
  try:
   p=self._scope(request,'DELIVER_LOCAL');origin=self._review(request,'DELIVER_LOCAL',selector);rows=self._rows_with_receipt('DELIVER_LOCAL',origin)
   with WindowsPinnedFiles(rows)as pinned:
    for path in rows:pinned.check(path)
    self._check_live_status(pinned);admitted=[(op,pinned.check(normal(op['before']['path'])))for op in p['allowed_mutations']];payloads=[pinned.check(normal(op['approved_after']['path']))for op in p['allowed_mutations']]
    admission=self._persist_admission(admitted)
    objects=[{'operation_id':op['operation_id'],'path':normal(op['before']['path']),'admitted_before':op['before'],'approved_after':op['approved_after'],'write_attempted':False,'restore_attempted':False,'restore_status':'NOT_REQUIRED','restore_error':None}for op,_ in admitted]
    if before_pinned_write_probe is not None:
     require(p.get('test_hooks_allowed')is True,'TEST_HOOK_NOT_ALLOWED');before_pinned_write_probe()
    for path in rows:pinned.check(path)
    try:
     for row,(op,_),raw in zip(objects,admitted,payloads):
      row['write_attempted']=True;write_started=True;f=pinned.handles[row['path']];self._write_fd(f,raw,op['operation_id'],'APPLY');f.seek(0);require(f.read()==raw,'WRITE_READBACK_MISMATCH')
    except Exception as e:
     error={'phase':'APPLY','type':type(e).__name__,'message':str(e)}
     for row,(op,old)in reversed(list(zip(objects,admitted))):
      if not row['write_attempted']:continue
      row['restore_attempted']=True
      try:
       f=pinned.handles[row['path']];self._write_fd(f,old,op['operation_id'],'RESTORE');f.seek(0);require(f.read()==old,'RESTORE_READBACK_MISMATCH');row['restore_status']='RESTORED_AND_READ_BACK'
      except Exception as restore_error:
       row['restore_status']='RESTORE_FAILED_OR_UNVERIFIED';row['restore_error']={'type':type(restore_error).__name__,'message':str(restore_error)}
  except Exception as e:
   # Before the first target write this is a precheck/admission failure, not a
   # successful publication. No blanket assertion that all external bytes stayed still.
   if error is None:error={'phase':'PRECHECK_OR_ADMISSION'if not write_started else'EXECUTION_STATE_ERROR','type':type(e).__name__,'message':str(e)}
  after=self._target_snapshot();entry_map={x['operation_id']:x['actual']for x in entry};after_map={x['operation_id']:x['actual']for x in after}
  def identical(a,b):return a is not None and b is not None and a['sha256']==b['sha256']and a['bytes']==b['bytes']
  observed_entry_equal=all(identical(entry_map.get(x['operation_id']),x['actual'])for x in after)if all(x['actual']is not None for x in entry+after)else None
  admitted_equal=all(identical(row['admitted_before'],after_map.get(row['operation_id']))for row in objects)if objects and all(after_map.get(x['operation_id'])is not None for x in objects)else None
  after_matches_approved=all(identical(row['approved_after'],after_map.get(row['operation_id']))for row in objects)if objects and all(after_map.get(x['operation_id'])is not None for x in objects)else None
  if error is None and write_started and after_matches_approved is not True:error={'phase':'POST_WRITE_READBACK','type':'ObservedStateChangedOrUnreadable','message':'Final observed target manifest does not establish exact approved bytes; do not adopt'}
  if error is None and write_started:status='APPLIED'
  elif not write_started:status='PRECHECK_REJECTED'
  elif admitted_equal is True and all(not x['write_attempted']or x['restore_status']=='RESTORED_AND_READ_BACK'for x in objects):status='WRITE_FAILED_RESTORED'
  else:status='WRITE_FAILED_UNRESOLVED'
  for row in objects:row['actual_after']=after_map.get(row['operation_id'])
  return {'schema':'V7_FDE_LOCAL_MUTATION_RESULT_V2','status':status,'safe_to_adopt':status=='APPLIED','write_started':write_started,'guard_target_write_attempted':write_started,'targets_equal_entry_snapshot':observed_entry_equal,'targets_equal_admitted_before':admitted_equal,'targets_equal_approved_after':after_matches_approved,'restoration_verified':status=='WRITE_FAILED_RESTORED','requires_manual_resolution':status=='WRITE_FAILED_UNRESOLVED','entry_targets':entry,'after_targets':after,'objects':objects,'admission_backups':admission,'review_origin':origin,'error':error,'platform_hard_gate':False,'cross_file_atomic_visibility':False,'crash_or_power_loss_recovery_guaranteed':False}
