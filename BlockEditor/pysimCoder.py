#!/usr/bin/python3

import argparse
import os
import sys

from supsisim.dgmformat import DgmFormatError
from supsisim.dialg import DgmOpenAction
from supsisim.library import Library
from supsisim.pyEdit import NewEditorMainWindow
from supsisim.qtvers import *
from supsisim.runtime.rundir import prepareRunDir


def parse_args() -> tuple[argparse.Namespace, list]:
    """Parse passed arguments and return result."""
    parser = argparse.ArgumentParser("pysimCoder", description="pysimCoder")
    parser.add_argument(
        "-g",
        "--generate",
        action="store_true",
        help="Generate the code without opening diagram",
    )
    parser.add_argument(
        "--run-dir",
        nargs="?",
        const="",
        default=None,
        metavar="DIR",
        help="With -g: write context.json to DIR (created if missing) and "
        "print DIR; without DIR a new run directory is made where the "
        "editor's double-click finds it.",
    )
    parser.add_argument(
        "FILENAME",
        nargs="?",
        default=None,
        help="Name of the file to be opened. Leaving this argument opens empty diagram.",
    )
    args, unknown = parser.parse_known_args()
    if args.run_dir is not None and not args.generate:
        parser.error("--run-dir needs -g")
    if args.run_dir and args.FILENAME is None:
        # `-g --run-dir x.dgm`: the optional DIR swallowed the diagram
        parser.error("--run-dir took %r as DIR; to make a new run directory "
                     "write -g x.dgm --run-dir" % args.run_dir)
    return args, unknown


if __name__ == "__main__":
    args, unknown = parse_args()
    filename = args.FILENAME

    if filename is not None:
        if filename[-4:] != ".dgm":
            filename = filename + ".dgm"
        if not os.path.isfile(filename):
            filename = "untitled"
    else:
        filename = "untitled"

    if args.generate:
        if filename == "untitled":
            raise NameError("You must enter a valid pysimCoder digram file")
        if args.run_dir is not None:
            runDir = prepareRunDir(args.run_dir, QFileInfo(filename).baseName())
            os.environ["PYSIM_RUN_DIR"] = runDir
            print(runDir, flush=True)
        app = QApplication(unknown)

        fname = str(QFileInfo(filename).baseName())
        try:
            main = NewEditorMainWindow(fname, QFileInfo(filename).absolutePath(), None)
        except DgmFormatError as e:
            sys.exit("Cannot load diagram: " + str(e))
        main.headless = True
        idle = main.statusLabel.text()
        ret = main.codegenAct()
        status = main.statusLabel.text()
        app.deleteLater()
        if os.path.exists("tmp.py"):   # not written when a check failed
            os.remove("tmp.py")
        if not ret:
            if status != idle:   # set by code generation: the reason it failed
                print(status, file=sys.stderr)
            sys.exit("Failed to generate C code")
    else:
        app = QApplication(unknown)
        screen = app.primaryScreen()
        rect = screen.availableGeometry()
        h = int(rect.height() * 0.9)

        library = Library()
        library.setGeometry(0, 0, 400, h)
        library.setMaximumWidth(400)
        library.setMinimumWidth(400)
        library.show()
        library.setWindowState(Qt.WindowState.WindowMaximized)

        if filename == "untitled":
            library.newFile()
            library.setWindowState(Qt.WindowState.WindowMaximized)
        else:
            action = library.fopen(filename, fromCmdLine=True)
            if action == DgmOpenAction.UPGRADED:
                # the upgraded copy is not opened, close gracefully
                print("Diagram %s was upgraded to a new file, please open it." % filename)
                library.close()
                app.deleteLater()
                sys.exit(0)
            if action == DgmOpenAction.OPEN:
                library.setWindowState(Qt.WindowState.WindowMinimized)
        ret = app.exec()
        app.deleteLater()

