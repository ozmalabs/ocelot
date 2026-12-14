//! Small source compatibility helpers for the PyO3 0.22 -> 0.27 migration.
//! Keep the old binding call sites readable while targeting Python 3.14.

use pyo3::prelude::{Bound, PyObject, PyResult, Python};
use pyo3::types::{PyBytes, PyDict, PyFrozenSet, PyList, PySet, PyTuple};
use pyo3::{IntoPyObject, IntoPyObjectExt};

pub(crate) trait IntoPyCompat<'py>: IntoPyObject<'py> {
    fn into_py(self, py: Python<'py>) -> PyObject
    where
        Self: Sized,
    {
        self.into_py_any(py)
            .expect("infallible Python value conversion")
    }
}

impl<'py, T: IntoPyObject<'py>> IntoPyCompat<'py> for T {}

pub(crate) trait PyDictBoundCompat {
    fn new_bound<'py>(py: Python<'py>) -> Bound<'py, PyDict>;
}

impl PyDictBoundCompat for PyDict {
    fn new_bound<'py>(py: Python<'py>) -> Bound<'py, PyDict> {
        PyDict::new(py)
    }
}

pub(crate) trait PyListBoundCompat {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> Bound<'py, PyList>
    where
        T: IntoIterator<Item = U>,
        T::IntoIter: ExactSizeIterator,
        U: IntoPyObject<'py>;
    fn empty_bound<'py>(py: Python<'py>) -> Bound<'py, PyList>;
}

impl PyListBoundCompat for PyList {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> Bound<'py, PyList>
    where
        T: IntoIterator<Item = U>,
        T::IntoIter: ExactSizeIterator,
        U: IntoPyObject<'py>,
    {
        PyList::new(py, elements).expect("infallible Python list conversion")
    }

    fn empty_bound<'py>(py: Python<'py>) -> Bound<'py, PyList> {
        PyList::empty(py)
    }
}

pub(crate) trait PyTupleBoundCompat {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> Bound<'py, PyTuple>
    where
        T: IntoIterator<Item = U>,
        T::IntoIter: ExactSizeIterator,
        U: IntoPyObject<'py>;
}

impl PyTupleBoundCompat for PyTuple {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> Bound<'py, PyTuple>
    where
        T: IntoIterator<Item = U>,
        T::IntoIter: ExactSizeIterator,
        U: IntoPyObject<'py>,
    {
        PyTuple::new(py, elements).expect("infallible Python tuple conversion")
    }
}

pub(crate) trait PyBytesBoundCompat {
    fn new_bound<'py>(py: Python<'py>, bytes: &[u8]) -> Bound<'py, PyBytes>;
}

impl PyBytesBoundCompat for PyBytes {
    fn new_bound<'py>(py: Python<'py>, bytes: &[u8]) -> Bound<'py, PyBytes> {
        PyBytes::new(py, bytes)
    }
}

pub(crate) trait PyFrozenSetBoundCompat {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> PyResult<Bound<'py, PyFrozenSet>>
    where
        T: IntoIterator<Item = U>,
        U: IntoPyObject<'py>;
}

impl PyFrozenSetBoundCompat for PyFrozenSet {
    fn new_bound<'py, T, U>(py: Python<'py>, elements: T) -> PyResult<Bound<'py, PyFrozenSet>>
    where
        T: IntoIterator<Item = U>,
        U: IntoPyObject<'py>,
    {
        PyFrozenSet::new(py, elements)
    }
}

pub(crate) trait PySetBoundCompat {
    fn empty_bound<'py>(py: Python<'py>) -> PyResult<Bound<'py, PySet>>;
}

impl PySetBoundCompat for PySet {
    fn empty_bound<'py>(py: Python<'py>) -> PyResult<Bound<'py, PySet>> {
        PySet::empty(py)
    }
}
