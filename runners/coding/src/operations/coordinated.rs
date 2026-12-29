//! Whole requests that bind a set of files before any edit can run.
//! Discovery and exact-snapshot replay use the same parser and binder.
use super::{file_limit, history, projection, reexport, route};
use crate::{evidence::Evidence, source::*, Contents, Request, Snapshot};
pub(crate) use route::{infer_route, Diagnosis};

/// Cheap discovery filter, including continued lines. Always confirm
/// the binding and its scope in the syntax tree before selecting a file.
pub(crate) fn might_define(text: &str, keyword: &str, name: &str) -> bool {
    text.match_indices(keyword).any(|(pos, word)| {
        let tail = &text[pos + word.len()..];
        let rest = tail.trim_start_matches(|c: char| c.is_whitespace() || c == '\\');
        tail.len() != rest.len()
            && rest
                .strip_prefix(name)
                .is_some_and(|v| !v.starts_with(|c: char| c.is_alphanumeric() || c == '_'))
    })
}

pub(crate) enum Goal {
    Reexport(reexport::Goal),
    Projection(Box<projection::Goal>),
    History(history::Goal),
    Limit(file_limit::Limit),
    Route(route::Goal),
}

pub(crate) enum Plan {
    Reexport(Box<reexport::Plan>),
    Projection(Box<projection::Plan>),
    History(Box<history::Plan>),
    Limit(file_limit::Plan),
    Route(route::Plan),
}

pub(crate) fn parse(input: &str) -> Result<Option<Goal>> {
    if let Some(items) = reexport::parse(input)? {
        return Ok(Some(Goal::Reexport(items)));
    }
    if let Some(rule) = projection::parse(input)? {
        return Ok(Some(Goal::Projection(Box::new(rule))));
    }
    if let Some(history) = history::parse(input)? {
        return Ok(Some(Goal::History(history)));
    }
    if let Some(limit) = file_limit::parse(input)? {
        return Ok(Some(Goal::Limit(limit)));
    }
    Ok(route::parse(input)?.map(Goal::Route))
}

impl Goal {
    pub(crate) fn output(&self) -> Option<&str> {
        match self {
            Self::History(goal) => Some(&goal.output),
            _ => None,
        }
    }

    pub(crate) fn request(&self, input: &str, sources: &[Snapshot]) -> Result<Request> {
        match self {
            Self::Reexport(goal) => goal.request(input, sources),
            Self::History(goal) => goal.request(input, sources),
            Self::Projection(goal) => goal.request(input, sources),
            Self::Limit(goal) => goal.request(input, sources),
            Self::Route(goal) => goal.request(input, sources),
        }
    }

    pub(crate) fn bind(
        self,
        graph: &mut Evidence,
        files: &Contents<'_>,
        instruction: &str,
    ) -> Result<Plan> {
        match self {
            Self::Reexport(goal) => goal
                .bind(graph, files, instruction)
                .map(Box::new)
                .map(Plan::Reexport),
            Self::Projection(goal) => goal
                .bind(graph, files, instruction)
                .map(Box::new)
                .map(Plan::Projection),
            Self::History(goal) => goal
                .bind(graph, files, instruction)
                .map(Box::new)
                .map(Plan::History),
            Self::Limit(goal) => goal.bind(graph, files, instruction).map(Plan::Limit),
            Self::Route(goal) => goal.bind(graph, files, instruction).map(Plan::Route),
        }
    }
}

impl Plan {
    pub(crate) fn edits(
        &self,
        src: &Source<'_>,
        path: &str,
        graph: &mut Evidence,
    ) -> Result<Vec<Edit>> {
        match self {
            Self::Reexport(plan) => plan.edits(src, path, graph),
            Self::History(plan) => plan.edits(src, path, graph),
            Self::Projection(plan) => plan.edits(src, path, graph),
            Self::Limit(plan) => plan.edits(src, path, graph),
            Self::Route(plan) => plan.edits(src, path, graph),
        }
    }
}
