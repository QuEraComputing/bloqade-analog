"""Regression tests for remote tasks that were never submitted, or whose
`task_result_ir` is `None`."""

import pytest

import bloqade.analog
from bloqade.analog import dumps, loads, start
from bloqade.analog.task.base import Geometry, CustomRemoteTaskABC
from bloqade.analog.task.batch import RemoteBatch
from bloqade.analog.task.quera import QuEraTask
from bloqade.analog.task.braket import BraketTask
from bloqade.analog.task.exclusive import ExclusiveRemoteTask
from bloqade.analog.submission.mock import MockBackend
from bloqade.analog.submission.braket import BraketBackend
from bloqade.analog.submission.ir.task_results import (
    QuEraTaskResults,
    QuEraTaskStatusCode,
)


@pytest.fixture
def program():
    return (
        start.add_position((0, 0))
        .rydberg.rabi.amplitude.uniform.piecewise_linear(
            [0.1, "time", 0.1], [0, 15, 15, 0]
        )
        .batch_assign(time=[0.1, 0.5])
    )


@pytest.fixture
def unsubmitted_exclusive_batch(program, monkeypatch):
    # `ExclusiveRemoteTask` builds an `HTTPHandler` from these env vars; no
    # request is made because nothing is ever submitted.
    monkeypatch.setenv("ZAPIER_WEBHOOK_URL", "https://zapier.test")
    monkeypatch.setenv("ZAPIER_WEBHOOK_KEY", "key")
    monkeypatch.setenv("VERCEL_API_URL", "https://vercel.test")

    batch = program.quera.custom()._compile_custom_batch(10, ExclusiveRemoteTask)
    assert len(batch.tasks) == 2
    for task in batch.tasks.values():
        assert task.task_result_ir is None
    return batch


@pytest.mark.parametrize("method", ["fetch", "pull"])
def test_exclusive_task_fetch_pull_without_result(unsubmitted_exclusive_batch, method):
    task = unsubmitted_exclusive_batch.tasks[0]
    with pytest.raises(ValueError, match="Task ID not found."):
        getattr(task, method)()


@pytest.mark.parametrize("method", ["fetch", "pull", "retrieve"])
def test_remote_batch_fetch_pull_retrieve_with_unsubmitted_exclusive_tasks(
    unsubmitted_exclusive_batch, method
):
    with pytest.raises(ValueError, match="Task ID not found."):
        getattr(unsubmitted_exclusive_batch, method)()


def test_exclusive_task_id_is_none_when_unsubmitted(unsubmitted_exclusive_batch):
    for task in unsubmitted_exclusive_batch.tasks.values():
        assert task.task_id is None


def test_remote_batch_metric_and_repr_with_unsubmitted_exclusive_tasks(
    unsubmitted_exclusive_batch,
):
    metric = unsubmitted_exclusive_batch.tasks_metric()
    assert metric["task ID"].isna().all()
    assert metric["status"].isna().all()
    assert metric["shots"].tolist() == [10, 10]

    assert repr(unsubmitted_exclusive_batch) == str(metric)


def test_remote_batch_report_skips_unsubmitted_exclusive_tasks(
    unsubmitted_exclusive_batch,
):
    report = unsubmitted_exclusive_batch.report()
    assert len(report.dataframe) == 0
    assert report.metas == []


def test_remote_batch_serialization_with_unsubmitted_exclusive_tasks(
    unsubmitted_exclusive_batch,
):
    loaded = loads(dumps(unsubmitted_exclusive_batch))
    assert isinstance(loaded, RemoteBatch)
    assert list(loaded.tasks.keys()) == [0, 1]
    for task in loaded.tasks.values():
        assert isinstance(task, ExclusiveRemoteTask)
        assert task.task_id is None
        assert task.task_result_ir is None


def _mock_task_ir(program):
    return program.quera.mock()._compile(10).tasks[0].task_ir


def test_quera_task_loaded_with_null_result_fetch(program):
    task = QuEraTask(
        task_id=None,
        backend=MockBackend(),
        task_ir=_mock_task_ir(program),
        metadata={},
        task_result_ir=None,
    )
    loaded = loads(dumps(RemoteBatch(source=None, tasks={0: task})))
    assert loaded.tasks[0].task_result_ir is None

    with pytest.raises(ValueError, match="Task ID not found."):
        loaded.fetch()


def test_braket_task_loaded_with_null_result_fetch(program):
    task = BraketTask(
        task_id=None,
        backend=BraketBackend(),
        task_ir=_mock_task_ir(program),
        metadata={},
        task_result_ir=None,
    )
    loaded = loads(dumps(RemoteBatch(source=None, tasks={0: task})))
    assert loaded.tasks[0].task_result_ir is None

    with pytest.raises(ValueError, match="Task ID not found."):
        loaded.fetch()


class _FailingSubmitTask(CustomRemoteTaskABC):
    """Minimal custom task that relies on the base class `task_result_ir`
    property and always fails to submit."""

    def __init__(self, task_ir, metadata, parallel_decoder):
        self._task_ir = task_ir
        self._metadata = metadata
        self._parallel_decoder = parallel_decoder

    @classmethod
    def from_compile_results(cls, task_ir, metadata, parallel_decoder):
        return cls(task_ir, metadata, parallel_decoder)

    @property
    def geometry(self):
        return Geometry(self._task_ir.lattice.sites, self._task_ir.lattice.filling)

    @property
    def parallel_decoder(self):
        return self._parallel_decoder

    @property
    def metadata(self):
        return self._metadata

    @property
    def task_id(self):
        return None

    @property
    def task_ir(self):
        return self._task_ir

    def result(self):
        return self._task_result_ir

    def _result_exists(self):
        return False

    def fetch(self):
        return self

    def _submit(self):
        raise RuntimeError("custom submission failed")


def test_custom_task_result_ir_setter():
    assert CustomRemoteTaskABC.task_result_ir.fset is not None

    task = _FailingSubmitTask(None, {}, None)
    result = QuEraTaskResults(task_status=QuEraTaskStatusCode.Failed)
    task.task_result_ir = result
    assert task.task_result_ir is result


def test_custom_task_submission_error_is_reported(program, monkeypatch):
    # `RemoteBatch._submit` saves the partial batch and its errors on failure;
    # skip the file writes, the test task class is not serializable.
    saved = []
    monkeypatch.setattr(bloqade.analog, "save", lambda obj, path: saved.append(obj))

    with pytest.raises(
        RemoteBatch.SubmissionException, match="custom submission failed"
    ):
        program.quera.custom().run_async(10, _FailingSubmitTask)

    batch = next(obj for obj in saved if isinstance(obj, RemoteBatch))
    for task in batch.tasks.values():
        assert task.task_result_ir.task_status is QuEraTaskStatusCode.Unaccepted
