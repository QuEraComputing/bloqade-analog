# Emulation

Bloqade can run any analog program on your own computer by simulating the
[Rydberg Hamiltonian](background.md#rydberg-many-body-hamiltonian) directly. This is the fastest way to check a
program before spending hardware time on it, and it needs no cloud credentials.

There are two local backends:

| Backend | How to call it | Notes |
|---|---|---|
| Bloqade's Python emulator | `program.bloqade.python()` | Recommended. Supports blockade subspaces, batches, multiprocessing and direct access to the state vector. |
| Amazon Braket local simulator | `program.braket.local_emulator()` | Runs the same program through Braket's local simulator. Useful for checking that a program behaves the same way it will when submitted through Braket. |

## Running a program

Build a program as usual, then pick the backend and call `run` with the number of shots:

```python
from bloqade.analog.atom_arrangement import Chain

program = (
    Chain(3, lattice_spacing=6.1)
    .rydberg.rabi.amplitude.uniform.piecewise_linear(
        durations=[0.1, 1.0, 0.1], values=[0, 15.8, 15.8, 0]
    )
    .detuning.uniform.piecewise_linear(
        durations=[0.1, 1.0, 0.1], values=[-16.33, -16.33, 16.33, 16.33]
    )
)

results = program.bloqade.python().run(100)
```

`run` blocks until the simulation finishes and returns a batch of results. The Braket
backend has the same interface:

```python
braket_results = program.braket.local_emulator().run(100)
```

## Reading the results

Call `report()` on the results to get the measurement data:

```python
report = results.report()

report.bitstrings()         # one (shots, sites) array per task
report.counts()             # one {bitstring: count} dict per task
report.rydberg_densities()  # DataFrame of per-site Rydberg density per task
report.show()               # interactive plots in your browser
```

!!! warning "Bitstring convention"
    Following the hardware convention, a `0` in a bitstring means the atom was measured
    in the **Rydberg** state and a `1` means the ground state. `rydberg_densities()`
    already accounts for this. For the 3-atom chain above, the most common bitstring is
    `010`: the two outer atoms are in the Rydberg state.

## Sweeping parameters

Any value given as a string becomes a variable. Use `batch_assign` to run one simulation
per value. Each value becomes a separate task in the results:

```python
sweep = (
    Chain(3, lattice_spacing="a")
    .rydberg.rabi.amplitude.uniform.piecewise_linear(
        durations=[0.1, 1.0, 0.1], values=[0, 15.8, 15.8, 0]
    )
    .detuning.uniform.piecewise_linear(
        durations=[0.1, 1.0, 0.1], values=[-16.33, -16.33, 16.33, 16.33]
    )
    .batch_assign(a=[5.0, 6.1, 8.0])
)

sweep_results = sweep.bloqade.python().run(100)
sweep_results.report().rydberg_densities()  # one row per lattice spacing
```

To supply a value at run time instead, mark the variable with `args` and pass it to `run`:

```python
timed = (
    Chain(2, lattice_spacing=6.1)
    .rydberg.rabi.amplitude.uniform.constant(value=15.8, duration="t")
    .args(["t"])
)

timed.bloqade.python().run(100, args=(0.2,))
```

## Useful options for `bloqade.python().run`

| Option | Default | What it does |
|---|---|---|
| `blockade_radius` | `0.0` | Simulate only states where no two atoms closer than this radius (μm) are both excited. This shrinks the Hilbert space a lot for large blockaded systems. `0.0` uses the full space. |
| `interaction_picture` | `False` | Solve in the interaction picture. Use this if the solver reports `Problem is probably stiff`, which usually happens when atoms are very close together. |
| `multiprocessing`, `num_workers` | `False`, `None` | Run the tasks of a batch in parallel processes. |
| `cache_matrices` | `False` | Reuse Hamiltonian matrices between tasks when possible. Helps when a sweep only changes the pulse, not the geometry. |
| `solver_name`, `atol`, `rtol`, `nsteps` | `"dop853"`, `1e-7`, `1e-14`, max int | Passed to the SciPy ODE solver. |

!!! note "Memory"
    The full Hilbert space has 2<sup>N</sup> states for N atoms, so every extra atom
    doubles the size of the state vector. Setting `blockade_radius` removes the states
    where nearby atoms are both excited, which lets you simulate larger blockaded systems.

## Going beyond measurement samples

`run` returns sampled bitstrings, like the hardware would. To work with the exact
state vector or the Hamiltonian, use `run_callback` or `hamiltonian`.

`run_callback` evolves each task and calls your function with the final state vector,
the task's metadata and its Hamiltonian. It returns a list with one entry per task:

```python
import numpy as np

def ground_state_population(state, metadata, hamiltonian):
    return float(np.abs(state.data[0]) ** 2)

program.bloqade.python().run_callback(ground_state_population)
```

`hamiltonian` returns one emulation object per task. Each one gives you the Hamiltonian
and lets you evolve states yourself:

```python
(emulation,) = program.bloqade.python().hamiltonian()

emulation.hamiltonian.space.size   # Hilbert space dimension: 8 for 3 atoms
final_state = list(emulation.evolve())[-1]
```

## Next steps

Once a program behaves as expected on the emulator, the same program object can be
submitted to Aquila. See [Submitting to Hardware](quick_start.md#submitting-to-hardware)
in the quick start.
