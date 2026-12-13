"""The program `factai-dev`: the commands of its packages, mounted on one application."""

import typer

from factai.interfaces.cli import Program

from . import evaluation, replay

app = typer.Typer(
    name="factai-dev",
    add_completion=False,
    rich_markup_mode="rich",
    # A trace drawn by the library could show the variables of a frame: corpus text.
    pretty_exceptions_enable=False,
)


@app.callback()
def _program() -> None:
    """The tools for developing factai: what its records give when worked out again."""


app.command("replay")(replay.replay)
evaluation_app = typer.Typer(
    name="eval",
    add_completion=False,
    rich_markup_mode="rich",
    pretty_exceptions_enable=False,
    help="The cases of the evaluation: run with the model, then measured.",
)
evaluation_app.command("run")(evaluation.run_cases)
evaluation_app.command("report")(evaluation.report_runs)
app.add_typer(evaluation_app)

PROGRAM = Program(
    "factai-dev",
    app,
    (
        *(command.name for command in app.registered_commands if command.name),
        *(group.name for group in app.registered_groups if group.name),
    ),
)
