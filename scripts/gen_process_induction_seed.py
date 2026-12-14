#!/usr/bin/env python3
"""Generate bounded graph-rule induction for observed typed transitions."""
from __future__ import annotations
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'seeds'/'process_induction.json';AREA='process_induction'
def V(n):return {'type':'Var','name':n}
def L(x):return {'type':'Lit','value':x}
def T(x):return {'__term__':x}
def A(n,k):return {'type':'Attr','node':V(n),'key':k}
def N(n,e):return {'type':'Neighbours','node':V(n),'edge_type':e,'any_type':False}
def Eq(a,b):return {'type':'Eq','a':a,'b':b}
def Not(x):return {'type':'Not','arg':x}
def And(*xs):return {'type':'And','items':list(xs)}
def Or(*xs):return {'type':'Or','items':list(xs)}
def Lt(a,b):return {'type':'Lt','a':a,'b':b}
def Gt(a,b):return {'type':'Gt','a':a,'b':b}
def Plus(*xs):return {'type':'Plus','items':list(xs)}
def Concat(*xs):return {'type':'StringConcat','parts':list(xs)}
def Exists(source,var,pred):return {'type':'Exists','source':source,'var_name':var,'predicate':pred}
def Count(source):return {'type':'Count','source':source}
def key(obs):return Concat(A(obs,'owner_id'),L(':'),A(obs,'action_kind'),L(':'),A(obs,'object_type'),L(':'),A(obs,'feature_key'),L(':'),A(obs,'before_value'),L('->'),A(obs,'after_value'),L(':'),A(obs,'source_epoch'),L(':'),A(obs,'model_epoch'))

def same_hypothesis(hyp, obs):
 return And(Eq(A(hyp,'owner_id'),A(obs,'owner_id')),
            Eq(A(hyp,'action_kind'),A(obs,'action_kind')),
            Eq(A(hyp,'object_type'),A(obs,'object_type')),
            Eq(A(hyp,'feature_key'),A(obs,'feature_key')),
            Eq(A(hyp,'before_value'),A(obs,'before_value')),
            Eq(A(hyp,'after_value'),A(obs,'after_value')),
            Eq(A(hyp,'model_epoch'),A(obs,'model_epoch')),
            Eq(A(hyp,'frame_epoch'),A(obs,'frame_epoch')))

def verified_procedure_action_observation_rule():
    already_observed = Exists(
        N('ag','has_transition_observation'), 'old',
        Eq(A('old','event_id'),A('action','request_id')))
    observation_attrs = {
        'owner_id': T(A('target','owner_id')),
        'episode_id': T(A('action','procedure_call_id')),
        'event_id': T(A('action','request_id')),
        'source_epoch': T(A('action','source_epoch')),
        'model_epoch': T(A('target','model_epoch')),
        'frame_epoch': T(A('target','frame_epoch')),
        'object_id': T(A('action','task_context_id')),
        'object_type': 'procedure_task',
        'action_kind': T(A('action','action_key')),
        'feature_key': 'state_key',
        'before_value': T(A('action','precondition_state_key')),
        'after_value': T(A('observation','observed_state_key')),
        'status': 'observed',
        'evidence_origin': 'receipt_verified_procedure_execution',
        'procedure_id': T(A('target','procedure_id')),
        'procedure_version_id': T(A('target','version_id')),
        'procedure_step_index': T(A('action','procedure_step_index')),
        'procedure_branch': T(A('action','procedure_branch')),
        'branch_program_index': T(A('action','recovery_branch_cursor')),
        'task_context_id': T(A('action','task_context_id')),
    }
    receipt_attrs = {
        'owner_id': T(A('target','owner_id')),
        'episode_id': T(A('action','procedure_call_id')),
        'event_id': T(A('action','request_id')),
        'source_epoch': T(A('action','source_epoch')),
        'model_epoch': T(A('target','model_epoch')),
        'frame_epoch': T(A('target','frame_epoch')),
        'sink_receipt_id': T(A('action','sink_receipt_id')),
        'status': 'observed',
    }
    return {
        'name': 'pi_capture_receipted_procedure_execution',
        'area': AREA, 'order': 3, 'latency_class': 'background', 'batch': False,
        'match': [
            ['ag','has_model_learning_policy','pol'],
            ['ag','has_verified_procedure_action','action'],
            ['action','has_action_authorization','auth'],
            ['action','has_procedure_action_observation','observation'],
            ['action','has_procedure_execution','invocation'],
            ['invocation','executes_target_procedure','target'],
        ],
        'where': And(
            Eq(A('pol','enabled'),L(1.0)),
            Eq(A('action','status'),L('emitted')),
            Eq(A('action','candidate_provenance'),L('procedure_binding')),
            Not(Eq(A('action','task_context_id'),L(None))),
            Not(Eq(A('action','procedure_call_id'),L(None))),
            Not(Eq(A('action','precondition_state_key'),L(None))),
            Not(Eq(A('target','owner_id'),L(None))),
            Not(Eq(A('target','model_epoch'),L(None))),
            Not(Eq(A('target','frame_epoch'),L(None))),
            Eq(A('auth','status'),L('consumed')),
            Eq(A('auth','request_id'),A('action','request_id')),
            Eq(A('auth','action_key'),A('action','action_key')),
            Eq(A('auth','sink_route'),A('action','sink_route')),
            Eq(A('auth','source_epoch'),A('action','source_epoch')),
            Eq(A('observation','status'),L('verified')),
            Eq(A('observation','action_request_id'),A('action','request_id')),
            Eq(A('observation','sink_receipt_id'),A('action','sink_receipt_id')),
            Eq(A('observation','source_epoch'),A('action','source_epoch')),
            Eq(A('action','sink_receipt_id'),A('observation','sink_receipt_id')),
            Not(Eq(A('action','sink_receipt_id'),L(None))),
            Not(already_observed)),
        'effects': [
            ['add_node_if_absent','transition','TransitionObservation',observation_attrs],
            ['add_node_if_absent','action_receipt','TransitionActionReceipt',receipt_attrs],
            ['add_node_if_absent','outcome_receipt','TransitionOutcomeReceipt',receipt_attrs],
            ['add_edge','ag','has_transition_observation','transition',{}],
            ['add_edge','transition','has_action_receipt','action_receipt',{}],
            ['add_edge','transition','has_outcome_receipt','outcome_receipt',{}],
            ['add_edge','transition','sourced_from_procedure_action','action',{}],
            ['add_edge','transition','observed_in_procedure_execution','invocation',{}],
        ],
    }


def verified_planner_action_observation_rule():
    """Induce from receipt-backed deliberate actions before a procedure exists."""
    already_observed = Exists(
        N('ag', 'has_transition_observation'), 'old',
        Eq(A('old', 'event_id'), A('action', 'request_id')))
    observation_attrs = {
        'owner_id': T(A('revision', 'owner_id')),
        'episode_id': T(A('revision', 'request_id')),
        'event_id': T(A('action', 'request_id')),
        'source_epoch': T(A('action', 'source_epoch')),
        'model_epoch': T(A('revision', 'model_epoch')),
        'frame_epoch': T(A('revision', 'manifold_epoch')),
        'object_id': T(A('action', 'task_context_id')),
        'object_type': 'planned_task',
        'action_kind': T(A('action', 'action_key')),
        'feature_key': 'state_key',
        'before_value': T(A('frontier', 'state_key')),
        'after_value': T(A('observation', 'observed_state_key')),
        'status': 'observed',
        'evidence_origin': 'receipt_verified_deliberate_plan',
        'procedure_step_index': T(A('action', 'procedure_step_index')),
        'task_context_id': T(A('action', 'task_context_id')),
    }
    receipt_attrs = {
        'owner_id': T(A('revision', 'owner_id')),
        'episode_id': T(A('revision', 'request_id')),
        'event_id': T(A('action', 'request_id')),
        'source_epoch': T(A('action', 'source_epoch')),
        'model_epoch': T(A('revision', 'model_epoch')),
        'frame_epoch': T(A('revision', 'manifold_epoch')),
        'sink_receipt_id': T(A('action', 'sink_receipt_id')),
        'status': 'observed',
    }
    return {
        'name': 'pi_capture_receipted_deliberate_plan_action',
        'area': AREA, 'order': 3, 'latency_class': 'background', 'batch': False,
        'match': [
            ['ag', 'has_model_learning_policy', 'pol'],
            ['planner_request', 'has_system_two_decision_revision', 'revision'],
            ['revision', 'has_action_request', 'action'],
            ['action', 'has_path_arrival', 'arrival'],
            ['arrival', 'from_frontier', 'frontier'],
            ['action', 'has_action_authorization', 'auth'],
            ['action', 'has_action_observation', 'observation'],
        ],
        'where': And(
            Eq(A('pol', 'enabled'), L(1.0)),
            Eq(A('action', 'status'), L('emitted')),
            Eq(A('action', 'candidate_provenance'), L('imagined')),
            Not(Eq(A('action', 'task_context_id'), L(None))),
            Not(Eq(A('action', 'procedure_step_index'), L(None))),
            Eq(Count(N('action', 'has_path_arrival')), L(1)),
            Eq(Count(N('arrival', 'from_frontier')), L(1)),
            Not(Eq(A('revision', 'owner_id'), L(None))),
            Not(Eq(A('revision', 'model_epoch'), L(None))),
            Not(Eq(A('revision', 'manifold_epoch'), L(None))),
            Not(Eq(A('action', 'source_epoch'), L(None))),
            Eq(A('action', 'task_context_id'), A('revision', 'request_id')),
            Eq(A('auth', 'status'), L('consumed')),
            Eq(A('auth', 'request_id'), A('action', 'request_id')),
            Eq(A('auth', 'action_key'), A('action', 'action_key')),
            Eq(A('auth', 'sink_route'), A('action', 'sink_route')),
            Eq(A('auth', 'source_epoch'), A('action', 'source_epoch')),
            Eq(A('observation', 'status'), L('verified')),
            Eq(A('observation', 'action_request_id'), A('action', 'request_id')),
            Eq(A('observation', 'sink_receipt_id'), A('action', 'sink_receipt_id')),
            Eq(A('observation', 'source_epoch'), A('action', 'source_epoch')),
            Not(Eq(A('action', 'sink_receipt_id'), L(None))),
            Not(Eq(A('frontier', 'state_key'), L(None))),
            Not(already_observed)),
        'effects': [
            ['add_node_if_absent', 'transition', 'TransitionObservation', observation_attrs],
            ['add_node_if_absent', 'action_receipt', 'TransitionActionReceipt', receipt_attrs],
            ['add_node_if_absent', 'outcome_receipt', 'TransitionOutcomeReceipt', receipt_attrs],
            ['add_edge', 'ag', 'has_transition_observation', 'transition', {}],
            ['add_edge', 'transition', 'has_action_receipt', 'action_receipt', {}],
            ['add_edge', 'transition', 'has_outcome_receipt', 'outcome_receipt', {}],
            ['add_edge', 'transition', 'sourced_from_planner_action', 'action', {}],
            ['add_edge', 'transition', 'observed_in_plan_revision', 'revision', {}],
        ],
    }

def build_seed():
 rel=[('Agent','has_model_learning_policy','ModelLearningPolicy'),('Agent','has_transition_observation','TransitionObservation'),('Agent','has_verified_procedure_action','ActionRequest'),('CognitionPlanRequest','has_system_two_decision_revision','SystemTwoDecisionRevision'),('SystemTwoDecisionRevision','has_action_request','ActionRequest'),('ActionRequest','has_path_arrival','CognitionPlanPathArrival'),('ActionRequest','has_action_authorization','ActionAuthorization'),('ActionRequest','has_action_observation','ImaginedActionObservation'),('CognitionPlanPathArrival','from_frontier','CognitionPlanFrontier'),('TransitionObservation','sourced_from_planner_action','ActionRequest'),('TransitionObservation','observed_in_plan_revision','SystemTwoDecisionRevision'),('ActionRequest','has_procedure_action_observation','ProcedureActionObservation'),('ActionRequest','has_procedure_execution','ProcedureExecutionInvocation'),('ProcedureExecutionInvocation','executes_target_procedure','ProcedureDefinition'),('TransitionObservation','sourced_from_procedure_action','ActionRequest'),('TransitionObservation','observed_in_procedure_execution','ProcedureExecutionInvocation'),('TransitionObservation','has_action_receipt','TransitionActionReceipt'),('TransitionObservation','has_outcome_receipt','TransitionOutcomeReceipt'),('Agent','has_thinking_budget_request','ThinkingBudgetRequest'),('ThinkingBudgetRequest','funds_transition_observation','TransitionObservation'),('Agent','has_transition_learning_request','TransitionLearningRequest'),('TransitionLearningRequest','learns_from_transition','TransitionObservation'),('Agent','has_process_induction_hypothesis','ProcessInductionHypothesis'),('ProcessInductionHypothesis','supported_by_transition','TransitionObservation'),('ProcessInductionHypothesis','has_counterexample','ProcessCounterexample'),('Agent','has_transition_hypothesis','TransitionHypothesis'),('TransitionHypothesis','has_model_receipt','TransitionModelReceipt'),('TransitionModelReceipt','supported_by_transition','TransitionObservation'),('Agent','has_model_dependent_plan','ProcessPlan'),('Agent','has_process_prediction_query','ProcessPredictionQuery'),('Agent','has_process_prediction','ProcessPrediction'),('ProcessPrediction','predicts_for_query','ProcessPredictionQuery'),('ProcessPrediction','based_on_hypothesis','ProcessInductionHypothesis'),('ProcessPrediction','verified_by_transition','TransitionObservation')]
 rules=[]
 rules.append({'name':'pi_request_funded_transition_induction','area':AREA,'order':1,'latency_class':'hard_realtime','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_thinking_budget','budget'],['ag','has_network_mode_state','mode'],['ag','has_transition_observation','obs'],['obs','has_action_receipt','ar'],['obs','has_outcome_receipt','or']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('budget','enabled'),L(1.0)),Lt(Count(N('ag','has_thinking_budget_request')),A('pol','max_event_refs')),Eq(A('obs','status'),L('observed')),Eq(A('ar','status'),L('observed')),Eq(A('or','status'),L('observed')),Eq(A('obs','owner_id'),A('ar','owner_id')),Eq(A('obs','owner_id'),A('or','owner_id')),Eq(A('obs','episode_id'),A('ar','episode_id')),Eq(A('obs','episode_id'),A('or','episode_id')),Eq(A('obs','event_id'),A('ar','event_id')),Eq(A('obs','event_id'),A('or','event_id')),Eq(A('obs','source_epoch'),A('ar','source_epoch')),Eq(A('obs','source_epoch'),A('or','source_epoch')),Eq(A('obs','model_epoch'),A('ar','model_epoch')),Eq(A('obs','model_epoch'),A('or','model_epoch')),Eq(A('obs','frame_epoch'),A('ar','frame_epoch')),Eq(A('obs','frame_epoch'),A('or','frame_epoch')),Not(Exists(N('ag','has_thinking_budget_request'),'old',Eq(A('old','source_key'),A('obs','event_id'))))), 'effects':[['add_node','req','ThinkingBudgetRequest',{'requester_kind':'process_induction','requester_key':T(Concat(L('induce:'),A('obs','owner_id'),L(':'),A('obs','event_id'),L(':'),A('obs','model_epoch'))),'source_key':T(A('obs','event_id')),'source_epoch':T(A('obs','source_epoch')),'requested_epoch':T(A('mode','epoch')),'deadline_epoch':T(Plus(A('mode','epoch'),L(1.0))),'cost':T(A('pol','induction_cost')),'status':'pending'}],['add_edge','ag','has_thinking_budget_request','req',{}],['add_edge','req','draws_on_thinking_budget','budget',{}],['add_edge','req','funds_transition_observation','obs',{}]]})
 rules.append({'name':'pi_register_approved_transition','area':AREA,'order':2,'latency_class':'background','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_transition_observation','obs'],['req','funds_transition_observation','obs']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('obs','status'),L('observed')),Eq(A('req','status'),L('approved')),Not(Exists(N('ag','has_transition_learning_request'),'old',Eq(A('old','event_id'),A('obs','event_id'))))), 'effects':[['add_node','req2','TransitionLearningRequest',{'request_id':T(Concat(L('transition:'),A('obs','owner_id'),L(':'),A('obs','event_id'))),'owner_id':T(A('obs','owner_id')),'episode_id':T(A('obs','episode_id')),'event_id':T(A('obs','event_id')),'source_epoch':T(A('obs','source_epoch')),'model_epoch':T(A('obs','model_epoch')),'frame_epoch':T(A('obs','frame_epoch')),'status':'approved'}],['add_edge','ag','has_transition_learning_request','req2',{}],['add_edge','req2','learns_from_transition','obs',{}]]})
 same=And(Eq(A('o1','owner_id'),A('o2','owner_id')),Eq(A('o1','action_kind'),A('o2','action_kind')),Eq(A('o1','object_type'),A('o2','object_type')),Eq(A('o1','feature_key'),A('o2','feature_key')),Eq(A('o1','before_value'),A('o2','before_value')),Eq(A('o1','after_value'),A('o2','after_value')),Eq(A('o1','model_epoch'),A('o2','model_epoch')),Eq(A('o1','frame_epoch'),A('o2','frame_epoch')),Not(Eq(A('o1','object_id'),A('o2','object_id'))),Not(Eq(A('o1','episode_id'),A('o2','episode_id'))),Lt(A('o1','event_id'),A('o2','event_id')))
 rules.append({'name':'pi_mint_lifted_effect_from_two_objects','area':AREA,'order':10,'latency_class':'background','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_transition_learning_request','lr1'],['ag','has_transition_learning_request','lr2'],['lr1','learns_from_transition','o1'],['lr2','learns_from_transition','o2']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('lr1','status'),L('approved')),Eq(A('lr2','status'),L('approved')),Lt(Count(N('ag','has_process_induction_hypothesis')),A('pol','max_hypotheses')),same,Not(Exists(N('ag','has_process_induction_hypothesis'),'old',same_hypothesis('old','o1')))), 'effects':[['add_node','hyp','ProcessInductionHypothesis',{'hypothesis_key':T(key('o1')),'owner_id':T(A('o1','owner_id')),'action_kind':T(A('o1','action_kind')),'object_type':T(A('o1','object_type')),'feature_key':T(A('o1','feature_key')),'before_value':T(A('o1','before_value')),'after_value':T(A('o1','after_value')),'source_epoch':T(A('o1','source_epoch')),'model_epoch':T(A('o1','model_epoch')),'frame_epoch':T(A('o1','frame_epoch')),'support_count':2.0,'counterexample_count':0.0,'status':'candidate','law_kind':'empirical_effect'}],['add_edge','ag','has_process_induction_hypothesis','hyp',{}],['add_edge','hyp','supported_by_transition','o1',{}],['add_edge','hyp','supported_by_transition','o2',{}]]})
 rules.append({'name':'pi_attach_later_support','area':AREA,'order':11,'latency_class':'background','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_process_induction_hypothesis','hyp'],['ag','has_transition_learning_request','lr'],['lr','learns_from_transition','obs']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('lr','status'),L('approved')),Eq(A('hyp','status'),L('candidate')),Eq(A('hyp','owner_id'),A('obs','owner_id')),Eq(A('hyp','action_kind'),A('obs','action_kind')),Eq(A('hyp','object_type'),A('obs','object_type')),Eq(A('hyp','feature_key'),A('obs','feature_key')),Eq(A('hyp','before_value'),A('obs','before_value')),Eq(A('hyp','after_value'),A('obs','after_value')),Eq(A('hyp','model_epoch'),A('obs','model_epoch')),Eq(A('hyp','frame_epoch'),A('obs','frame_epoch')),Not(Exists(N('hyp','supported_by_transition'),'old',Eq(A('old','event_id'),A('obs','event_id'))))), 'effects':[['add_edge','hyp','supported_by_transition','obs',{}],['set_attr','hyp','support_count',T(Plus(A('hyp','support_count'),L(1.0)))]]})
 rules.append({'name':'pi_append_counterexample_and_dispute','area':AREA,'order':12,'latency_class':'background','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_process_induction_hypothesis','hyp'],['ag','has_transition_learning_request','lr'],['lr','learns_from_transition','obs']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('lr','status'),L('approved')),Eq(A('hyp','status'),L('candidate')),Eq(A('hyp','owner_id'),A('obs','owner_id')),Eq(A('hyp','action_kind'),A('obs','action_kind')),Eq(A('hyp','object_type'),A('obs','object_type')),Eq(A('hyp','feature_key'),A('obs','feature_key')),Eq(A('hyp','before_value'),A('obs','before_value')),Eq(A('hyp','frame_epoch'),A('obs','frame_epoch')),Eq(A('hyp','model_epoch'),A('obs','model_epoch')),Not(Eq(A('hyp','after_value'),A('obs','after_value'))),Not(Exists(N('hyp','has_counterexample'),'old',Eq(A('old','event_id'),A('obs','event_id'))))), 'effects':[['add_node','ce','ProcessCounterexample',{'event_id':T(A('obs','event_id')),'episode_id':T(A('obs','episode_id')),'observed_after_value':T(A('obs','after_value')),'status':'observed'}],['add_edge','hyp','has_counterexample','ce',{}],['add_edge','ce','counterexample_transition','obs',{}],['set_attr','hyp','status','disputed'],['set_attr','hyp','counterexample_count',T(Plus(A('hyp','counterexample_count'),L(1.0)))]]})
 rules.append({'name':'pi_invalidate_old_model_plan','area':AREA,'order':19,'latency_class':'hard_realtime','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_model_dependent_plan','plan'],['ag','has_transition_learning_request','lr'],['lr','learns_from_transition','obs']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('lr','status'),L('approved')),Eq(A('plan','status'),L('current')),Eq(A('plan','owner_id'),A('obs','owner_id')),Lt(A('plan','model_epoch'),A('obs','model_epoch'))), 'effects':[['set_attr','plan','status','stale'],['set_attr','plan','stale_reason','model_epoch_changed'],['set_attr','plan','invalidated_by_event',T(A('obs','event_id'))]]})
 rules.append({'name':'pi_predict_from_lifted_effect','area':AREA,'order':20,'latency_class':'hard_realtime','batch':False,'match':[['ag','has_model_learning_policy','pol'],['ag','has_process_induction_hypothesis','hyp'],['ag','has_process_prediction_query','q']], 'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('hyp','status'),L('candidate')),Eq(A('q','status'),L('pending')),Eq(A('q','owner_id'),A('hyp','owner_id')),Eq(A('q','action_kind'),A('hyp','action_kind')),Eq(A('q','object_type'),A('hyp','object_type')),Eq(A('q','feature_key'),A('hyp','feature_key')),Eq(A('q','before_value'),A('hyp','before_value')),Eq(A('q','frame_epoch'),A('hyp','frame_epoch')),Eq(A('q','model_epoch'),A('hyp','model_epoch')),Not(Exists(N('ag','has_process_prediction'),'old',Eq(A('old','query_id'),A('q','query_id'))))), 'effects':[['add_node','prediction','ProcessPrediction',{'query_id':T(A('q','query_id')),'owner_id':T(A('q','owner_id')),'object_id':T(A('q','object_id')),'expected_after_value':T(A('hyp','after_value')),'model_epoch':T(A('hyp','model_epoch')),'status':'predicted','evidence_status':'predicted'}],['add_edge','ag','has_process_prediction','prediction',{}],['add_edge','prediction','predicts_for_query','q',{}],['add_edge','prediction','based_on_hypothesis','hyp',{}],['set_attr','q','status','predicted'] ]})
 # Materialize the evidence-supported effect as a TransitionHypothesis view
 # source. The world equations remain outside this seed; each model carries
 # the two distinct observations from which the finite categorical effect was
 # induced.
 rules.append({'name':'pi_materialize_receipted_transition_model','area':AREA,'order':21,'latency_class':'background','batch':False,
  'match':[['ag','has_model_learning_policy','pol'],['ag','has_process_induction_hypothesis','hyp'],['hyp','supported_by_transition','o1'],['hyp','supported_by_transition','o2']],
  'where':And(Eq(A('pol','enabled'),L(1.0)),Eq(A('hyp','status'),L('candidate')),Gt(A('hyp','support_count'),L(1.0)),Lt(A('o1','event_id'),A('o2','event_id')),Not(Exists(N('ag','has_transition_hypothesis'),'old',Eq(A('old','hypothesis_key'),A('hyp','hypothesis_key'))))),
  'effects':[['add_node','th','TransitionHypothesis',{'hypothesis_key':T(A('hyp','hypothesis_key')),'owner_id':T(A('hyp','owner_id')),'source_epoch':T(A('hyp','source_epoch')),'model_epoch':T(A('hyp','model_epoch')),'frame_epoch':T(A('hyp','frame_epoch')),'probe_epoch':0.0,'source_state_kind':T(A('hyp','before_value')),'action_kind':T(A('hyp','action_kind')),'successor_state_kind':T(A('hyp','after_value')),'status':'candidate','effect_evaluation':'observed_categorical_transition'}],['add_edge','ag','has_transition_hypothesis','th',{}],['add_node','mr','TransitionModelReceipt',{'hypothesis_key':T(A('hyp','hypothesis_key')),'owner_id':T(A('hyp','owner_id')),'source_epoch':T(A('hyp','source_epoch')),'model_epoch':T(A('hyp','model_epoch')),'frame_epoch':T(A('hyp','frame_epoch')),'support_count':T(A('hyp','support_count')),'status':'verified_observations'}],['add_edge','th','has_model_receipt','mr',{}],['add_edge','mr','supported_by_transition','o1',{}],['add_edge','mr','supported_by_transition','o2',{}]]})
 rules.append({'name':'pi_retire_disputed_transition_model','area':AREA,'order':22,'latency_class':'hard_realtime','batch':False,
  'match':[['ag','has_process_induction_hypothesis','hyp'],['ag','has_transition_hypothesis','th'],['th','has_model_receipt','mr']],
  'where':And(Eq(A('hyp','status'),L('disputed')),Eq(A('th','status'),L('candidate')),Eq(A('hyp','hypothesis_key'),A('th','hypothesis_key')),Eq(A('mr','status'),L('verified_observations'))),
  'effects':[['set_attr','th','status','disputed'],['set_attr','mr','status','disputed_by_counterexample']]})
 rules.append(verified_procedure_action_observation_rule())
 rules.append(verified_planner_action_observation_rule())
 return {'id':'process_induction','version':'1.0.0','depends_on':['experience_signature','thinking_budget'],'self_load_only':True,'area':AREA,'description':'P8.02: source-bound native induction of a finite typed feature-change effect portfolio from funded observed transitions.','microtheory':{'name':AREA,'description':'Learn only witnessed action-conditioned effects and retain counterevidence.'},'nodes':[{'local_id':0,'type':'ModelLearningPolicy','attrs':{'name':'model_learning_policy','enabled':0.0,'max_hypotheses':32.0,'max_event_refs':200.0,'max_rule_steps':2000.0,'induction_cost':1.0}}],'edges':[{'src':{'role':'agent_root'},'type':'has_model_learning_policy','tgt':{'local':0},'attrs':{}}],'productions':[{'provenance':f'seed:{AREA}:{e}:{s}:{t}','src':{'type':s,'var':'src'},'edge_type':e,'tgt':{'type':t,'var':'tgt'}} for s,e,t in rel],'rules':rules}
if __name__=='__main__':OUT.write_text(json.dumps(build_seed(),indent=2,ensure_ascii=False)+'\n',encoding='utf-8');print(OUT)
