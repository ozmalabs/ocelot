//! Small standalone build of the exact DSL projection modules, without PyO3.
#[path = "../../dsl/src/component_aperture.rs"]
pub mod component_aperture;
#[path = "../../dsl/src/component_cache.rs"]
pub mod component_cache;
#[path = "../../dsl/src/component_contract.rs"]
pub mod component_contract;
#[path = "../../dsl/src/component_placement.rs"]
pub mod component_placement;
#[path = "../../dsl/src/component_residency.rs"]
pub mod component_residency;
#[path = "../../dsl/src/component_selection.rs"]
pub mod component_selection;
