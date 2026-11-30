from bokeh.io import save

from bloqade.analog import start
from bloqade.analog.visualization.task_visualize import get_lattice_figure
from bloqade.analog.submission.ir.task_specification import Lattice


def test_lattice_figure_with_int_filling():
    # Lattice.filling is List[int] in the task IR (issue #1034)
    lattice = Lattice(sites=[(0.0, 0.0), (5e-6, 0.0)], filling=[1, 0])
    save(get_lattice_figure(lattice))


def test_task_ir_figure():
    program = (
        start.add_position([(0, 0), (0, 6.1)])
        .add_position((0, 12.2), filling=False)
        .rydberg.rabi.amplitude.uniform.piecewise_linear(
            [0.1, 1.0, 0.1], [0, 15, 15, 0]
        )
        .detuning.uniform.constant(0, 1.2)
    )
    task_ir = program.quera.mock().run_async(10).tasks[0].task_ir
    assert task_ir.lattice.filling == [1, 1, 0]
    save(task_ir.figure())
