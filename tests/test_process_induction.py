"""P8.02 native graph-rule tests for bounded transition induction."""
import json
from pathlib import Path
from substrate_rs import _native
from scripts.gen_process_induction_seed import build_seed
ROOT=Path(__file__).resolve().parents[1]

def _boot(enabled=True,budget=100):
 s=_native.Substrate();ag=s.add_node('Agent',{})
 for name in ('default_mode_core','thinking_budget','cognition_signature','experience_signature'):
  s.load_seed_manifest(json.loads((ROOT/'seeds'/f'{name}.json').read_text()),ag)
 result=s.load_seed_manifest(build_seed(),ag);assert result['rules_skipped']==[],result
 for n in s.nodes('ThinkingBudget'):
  s.set_attr(n,'enabled',1.);s.set_attr(n,'remaining',float(budget));s.set_attr(n,'last_refill_epoch',10.)
 s.set_attr(s.nodes('NetworkModeState')[0],'epoch',10.)
 s.set_attr(s.nodes('ModelLearningPolicy')[0],'enabled',1. if enabled else 0.)
 return s,ag

def _transition(s,ag,i,obj,after,*,before='cold',action='warm',object_type='Widget',feature='temperature',owner='owner-a',model=2,source=3,receipt=True):
 ep=f'episode-{i}';event=f'event-{i}'
 obs=s.add_node('TransitionObservation',{'owner_id':owner,'episode_id':ep,'event_id':event,'object_id':obj,'object_type':object_type,'action_kind':action,'feature_key':feature,'before_value':before,'after_value':after,'source_epoch':source,'model_epoch':model,'frame_epoch':5,'status':'observed'})
 ar=s.add_node('TransitionActionReceipt',{'owner_id':owner,'episode_id':ep,'event_id':event,'source_epoch':source,'model_epoch':model,'frame_epoch':5,'status':'observed'})
 s.add_edge(ag,'has_transition_observation',obs);s.add_edge(obs,'has_action_receipt',ar)
 if receipt:
  r=s.add_node('TransitionOutcomeReceipt',{'owner_id':owner,'episode_id':ep,'event_id':event,'source_epoch':source,'model_epoch':model,'frame_epoch':5,'status':'observed'})
  s.add_edge(obs,'has_outcome_receipt',r)
 return obs

def _tick(s):
 for _ in range(30):
  if not s.run_rules(2000):return
 raise AssertionError('process-induction rules failed to reach fixpoint')

def _two_support(s,ag):
 _transition(s,ag,1,'object-1','warm')
 _transition(s,ag,2,'object-2','warm')
 _tick(s)
 return s.nodes('ProcessInductionHypothesis')

def test_effect_learned_from_trace():
 s,ag=_boot();hyps=_two_support(s,ag)
 assert len(hyps)==1
 attrs=s.node(hyps[0])['attrs']
 assert attrs['status']=='candidate' and attrs['after_value']=='warm'
 assert attrs['support_count']==2.0
 assert len(s.neighbours(hyps[0],'supported_by_transition'))==2
 assert all(s.node(n)['attrs']['status']=='approved' for n in s.nodes('TransitionLearningRequest'))

def test_unseen_object_binding():
 s,ag=_boot();hyps=_two_support(s,ag);hyp=hyps[0]
 query=s.add_node('ProcessPredictionQuery',{'query_id':'query-new-object','owner_id':'owner-a','object_id':'object-3','object_type':'Widget','action_kind':'warm','feature_key':'temperature','before_value':'cold','source_epoch':3,'model_epoch':2,'frame_epoch':5,'status':'pending'})
 s.add_edge(ag,'has_process_prediction_query',query);_tick(s)
 pred=s.nodes('ProcessPrediction');assert len(pred)==1
 assert s.node(pred[0])['attrs']['expected_after_value']=='warm'
 assert s.node(pred[0])['attrs']['evidence_status']=='predicted'
 assert s.node(query)['attrs'].get('after_value') is None
 assert s.neighbours(pred[0],'based_on_hypothesis')==[hyp]

def test_counterexample_revises_model():
 s,ag=_boot();hyps=_two_support(s,ag);hyp=hyps[0]
 _transition(s,ag,3,'object-3','cold',before='cold',source=8)
 _tick(s)
 assert s.node(hyp)['attrs']['status']=='disputed'
 assert s.node(hyp)['attrs']['counterexample_count']>=1
 assert s.neighbours(hyp,'has_counterexample')
 assert len(s.neighbours(hyp,'supported_by_transition'))==2
 assert s.node(s.nodes('TransitionHypothesis')[0])['attrs']['status']=='disputed'

def test_indistinguishable_hypotheses_retained():
 s,ag=_boot()
 _transition(s,ag,1,'object-1','warm')
 _transition(s,ag,2,'object-2','warm')
 _transition(s,ag,3,'object-3','hot')
 _transition(s,ag,4,'object-4','hot')
 _tick(s)
 by={s.node(n)['attrs']['after_value']:n for n in s.nodes('ProcessInductionHypothesis')}
 assert {'warm','hot'} <= set(by)
 assert all(s.node(n)['attrs']['status']=='disputed' for n in by.values())
 assert all(s.neighbours(n,'has_counterexample') for n in by.values())

def test_no_trace_no_model_and_disabled_policy():
 s,ag=_boot();_tick(s)
 assert not s.nodes('ProcessInductionHypothesis')
 s2,ag2=_boot(enabled=False);_transition(s2,ag2,1,'object-1','warm');_tick(s2)
 assert not s2.nodes('ProcessInductionHypothesis')

def test_mismatched_receipt_epoch_is_rejected():
 s,ag=_boot();obs=_transition(s,ag,1,'object-1','warm')
 rec=s.neighbours(obs,'has_outcome_receipt')[0];s.set_attr(rec,'model_epoch',99)
 _transition(s,ag,2,'object-2','warm');_tick(s)
 assert len(s.nodes('TransitionLearningRequest'))==1
 assert not s.nodes('ProcessInductionHypothesis')


def test_old_plan_invalidated_on_new_model_epoch():
 s,ag=_boot()
 plan=s.add_node('ProcessPlan',{'plan_id':'old-plan','owner_id':'owner-a','model_epoch':1,'status':'current'})
 s.add_edge(ag,'has_model_dependent_plan',plan)
 _transition(s,ag,1,'object-1','warm',model=2)
 _tick(s)
 attrs=s.node(plan)['attrs']
 assert attrs['status']=='stale'
 assert attrs['stale_reason']=='model_epoch_changed'

def test_transition_view_is_minted_from_receipted_observations_only():
 s,ag=_boot();_two_support(s,ag);_tick(s)
 models=s.nodes('TransitionHypothesis')
 assert len(models)==1
 model=s.node(models[0])['attrs']
 assert model['status']=='candidate'
 assert model['effect_evaluation']=='observed_categorical_transition'
 receipt=s.neighbours(models[0],'has_model_receipt')[0]
 assert s.node(receipt)['attrs']['status']=='verified_observations'
 assert len(s.neighbours(receipt,'supported_by_transition'))==2

def test_effect_support_accumulates_across_source_epochs_within_model_frame():
 s,ag=_boot()
 _transition(s,ag,1,'object-1','warm',source=3)
 _transition(s,ag,2,'object-2','warm',source=7)
 _tick(s)
 hypotheses=s.nodes('ProcessInductionHypothesis')
 assert len(hypotheses)==1
 hyp=hypotheses[0]
 assert s.node(hyp)['attrs']['support_count']==2.0
 supported=s.neighbours(hyp,'supported_by_transition')
 assert {s.node(obs)['attrs']['source_epoch'] for obs in supported}=={3,7}
 _transition(s,ag,3,'object-3','warm',source=9)
 _tick(s)
 assert s.nodes('ProcessInductionHypothesis')==[hyp]
 assert s.node(hyp)['attrs']['support_count']==3.0
 supported=s.neighbours(hyp,'supported_by_transition')
 assert {s.node(obs)['attrs']['source_epoch'] for obs in supported}=={3,7,9}
 query=s.add_node('ProcessPredictionQuery',{'query_id':'later-source-epoch',
  'owner_id':'owner-a','object_id':'object-3','object_type':'Widget',
  'action_kind':'warm','feature_key':'temperature','before_value':'cold',
  'source_epoch':11,'model_epoch':2,'frame_epoch':5,'status':'pending'})
 s.add_edge(ag,'has_process_prediction_query',query);_tick(s)
 predictions=s.nodes('ProcessPrediction')
 assert len(predictions)==1
 assert s.node(predictions[0])['attrs']['expected_after_value']=='warm'

def test_effect_support_does_not_cross_model_epochs():
 s,ag=_boot()
 _transition(s,ag,1,'object-1','warm',source=3,model=2)
 _transition(s,ag,2,'object-2','warm',source=7,model=3)
 _tick(s)
 assert not s.nodes('ProcessInductionHypothesis')

def _verified_procedure_action(s, ag, index, source_epoch, observed_after,
                               authorization_status='consumed'):
 target=s.add_node('ProcedureDefinition',{
  'procedure_id':'procedure-native-source','version_id':'procedure-native-source:v1',
  'owner_id':'owner-a','model_epoch':2,'frame_epoch':5})
 invocation=s.add_node('ProcedureExecutionInvocation',{
  'invocation_id':f'invocation-{index}','status':'completed'})
 s.add_edge(invocation,'executes_target_procedure',target)
 action=s.add_node('ActionRequest',{
  'request_id':f'procedure-action-{index}','status':'emitted',
  'candidate_provenance':'procedure_binding','procedure_call_id':f'call-{index}',
  'task_context_id':f'object-{index}','source_epoch':source_epoch,
  'action_key':'fill_role','precondition_state_key':'empty',
  'expected_state_key':'full','procedure_step_index':0,'procedure_branch':False,
  'sink_route':'native:fill','sink_receipt_id':f'sink-receipt-{index}'})
 s.add_edge(action,'has_procedure_execution',invocation)
 s.add_edge(ag,'has_verified_procedure_action',action)
 authorization=s.add_node('ActionAuthorization',{
  'status':authorization_status,'request_id':f'procedure-action-{index}',
  'action_key':'fill_role','sink_route':'native:fill','source_epoch':source_epoch})
 observation=s.add_node('ProcedureActionObservation',{
  'status':'verified','action_request_id':f'procedure-action-{index}',
  'sink_receipt_id':f'sink-receipt-{index}','source_epoch':source_epoch,
  'observed_state_key':observed_after})
 s.add_edge(action,'has_action_authorization',authorization)
 s.add_edge(action,'has_procedure_action_observation',observation)
 return action

def test_receipted_procedure_executions_feed_induction_and_later_counterexample():
 s,ag=_boot()
 _verified_procedure_action(s,ag,1,3,'full')
 _verified_procedure_action(s,ag,2,7,'full')
 _tick(s)
 observations=s.nodes('TransitionObservation')
 assert len(observations)==2
 assert {s.node(obs)['attrs']['source_epoch'] for obs in observations}=={3,7}
 assert all(s.node(obs)['attrs']['evidence_origin']==
            'receipt_verified_procedure_execution' for obs in observations)
 assert all(len(s.neighbours(obs,'has_action_receipt'))==1 and
            len(s.neighbours(obs,'has_outcome_receipt'))==1 for obs in observations)
 hypotheses=s.nodes('ProcessInductionHypothesis')
 assert len(hypotheses)==1
 hypothesis=hypotheses[0]
 assert s.node(hypothesis)['attrs']['support_count']==2.0
 assert len(s.neighbours(hypothesis,'supported_by_transition'))==2
 _verified_procedure_action(s,ag,3,9,'cold')
 _tick(s)
 assert s.node(hypothesis)['attrs']['status']=='disputed'
 assert s.node(hypothesis)['attrs']['counterexample_count']==1.0
 transition_model=s.nodes('TransitionHypothesis')[0]
 assert s.node(transition_model)['attrs']['status']=='disputed'

def test_receipted_deliberate_plan_action_is_induced_before_procedure_exists():
 s,ag=_boot()
 for index in (1,2):
  request_id=f'planned-task-{index}'
  event_id=f'planned-action-{index}'
  request=s.add_node('CognitionPlanRequest',{'request_id':request_id})
  revision=s.add_node('SystemTwoDecisionRevision',{
   'request_id':request_id,'owner_id':'owner-a','model_id':'model-a',
   'model_epoch':2,'manifold_epoch':5})
  s.add_edge(request,'has_system_two_decision_revision',revision)
  action=s.add_node('ActionRequest',{
   'request_id':event_id,'status':'emitted','candidate_provenance':'imagined',
   'source_epoch':index+2,'task_context_id':request_id,
   'procedure_step_index':0,'action_key':'probe_role','sink_route':'native:probe',
   'sink_receipt_id':f'native-receipt-{index}',
   'expected_state_key':'actual-ready'})
  s.add_edge(revision,'has_action_request',action)
  arrival=s.add_node('CognitionPlanPathArrival',{})
  frontier=s.add_node('CognitionPlanFrontier',{'state_key':'observed-start'})
  s.add_edge(action,'has_path_arrival',arrival)
  s.add_edge(arrival,'from_frontier',frontier)
  auth=s.add_node('ActionAuthorization',{
   'status':'consumed','request_id':event_id,'action_key':'probe_role',
   'sink_route':'native:probe','source_epoch':index+2})
  observation=s.add_node('ImaginedActionObservation',{
   'status':'verified','action_request_id':event_id,
   'source_epoch':index+2,'sink_receipt_id':f'native-receipt-{index}',
   'observed_state_key':'actual-ready'})
  s.add_edge(action,'has_action_authorization',auth)
  s.add_edge(action,'has_action_observation',observation)
 _tick(s)
 transitions=s.nodes('TransitionObservation')
 assert len(transitions)==2
 assert {s.node(item)['attrs']['evidence_origin'] for item in transitions}=={
  'receipt_verified_deliberate_plan'}
 assert {s.node(item)['attrs']['before_value'] for item in transitions}=={'observed-start'}
 assert {s.node(item)['attrs']['after_value'] for item in transitions}=={'actual-ready'}
 assert {s.node(item)['attrs']['object_id'] for item in transitions}=={
  'planned-task-1','planned-task-2'}
 assert all(len(s.neighbours(item,'has_action_receipt'))==1 and
            len(s.neighbours(item,'has_outcome_receipt'))==1 for item in transitions)
 hypotheses=s.nodes('ProcessInductionHypothesis')
 assert len(hypotheses)==1
 assert s.node(hypotheses[0])['attrs']['support_count']==2.0

def test_no_supplied_transition_hypothesis_is_ingested():
 s,ag=_boot();_two_support(s,ag);_tick(s)
 assert len(s.nodes('TransitionHypothesis'))==1
 assert s.node(s.nodes('TransitionHypothesis')[0])['attrs']['hypothesis_key'] == s.node(s.nodes('ProcessInductionHypothesis')[0])['attrs']['hypothesis_key']
