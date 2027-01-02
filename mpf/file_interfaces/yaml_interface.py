"""Contains the YamlInterface class for reading & writing YAML files."""
import copy
import os
import threading
from typing import Any, Iterable, Dict, List, Optional, Tuple

from ruamel import yaml
from ruamel.yaml.error import MarkedYAMLError

from mpf.core.file_interface import FileInterface

_thread_local = threading.local()


def _get_yaml():
    """Get or create a thread-isolated YAML instance."""
    if not hasattr(_thread_local, 'yaml'):
        _yaml_instance = yaml.YAML(typ='safe')
        _yaml_instance.default_flow_style = False
        _yaml_instance.line_break = ''
        _thread_local.yaml = _yaml_instance
    return _thread_local.yaml


class YamlInterface(FileInterface):

    """File interface for yaml files."""

    file_types = ['.yaml', '.yml']
    cache = False
    file_cache = dict()     # type: Dict[str, Any]

    def load(self, filename, expected_version_str=None, halt_on_error=True) -> dict:
        """Load a YAML file from disk.

        Args:
        ----
            filename: The file to load.
            expected_version_str: Version string to expect or None for no check.
            halt_on_error: Boolean which controls what happens if the file
                can't be loaded. (Not found, invalid format, etc. If True, MPF
                will raise an error and exit. If False, an empty config
                dictionary will be returned.

        Returns a dictionary of the settings from this YAML file.
        """
        if self.cache and filename in self.file_cache:
            return copy.deepcopy(self.file_cache[filename])

        config = dict()     # type: dict

        try:
            self.log.debug("Loading file: %s", filename)

            with open(filename, encoding='utf8') as f:
                if expected_version_str:
                    version_str = f.readline().strip()
                    if version_str != expected_version_str:
                        raise AssertionError("Version mismatch. Expected: {} Actual: {} Files: {}".format(
                            expected_version_str, version_str, filename))
                config = self.process(f)
                config = self.to_plain_dict(config)
        except MarkedYAMLError as e:
            mark = e.problem_mark
            msg = "YAML error found in file {}. Line {}, " \
                  "Position {}: {}".format(filename, mark.line + 1 if mark else None,
                                           mark.column + 1 if mark else None, e)

            if halt_on_error:
                raise ValueError(msg)

            self.log.warning(msg)
        except Exception as e:   # pylint: disable-msg=broad-except
            msg = "Error found in file {}: {}".format(filename, e)

            if halt_on_error:
                raise ValueError(msg)
            self.log.warning(msg)

        if self.cache and config:
            self.file_cache[filename] = copy.deepcopy(config)

        return config

    @staticmethod
    def to_plain_dict(data):
        """Recursively convert CommentedMap and CommentedSeq to Python dict and list respectively."""
        if isinstance(data, dict):
            return {key: YamlInterface.to_plain_dict(value) for key, value in data.items()}
        if isinstance(data, list):
            return [YamlInterface.to_plain_dict(item) for item in data]
        return data

    @staticmethod
    def process(data_string: Iterable[str]) -> dict:
        """Parse yaml from a string."""
        return _get_yaml().load(data_string)

    @staticmethod
    def _find_line_in_node(node: Any, key_path: List[str]) -> Optional[int]:
        """Walk a ruamel round-trip node along key_path and return the 1-based line number."""
        if not key_path or node is None:
            return None

        step = key_path[0]
        rest = key_path[1:]

        if isinstance(node, dict):
            if step not in node:
                return None
            lc_entry = getattr(node, "lc", None)
            line = None
            if lc_entry and hasattr(lc_entry, "data") and step in lc_entry.data:
                line = lc_entry.data[step][0] + 1
            if not rest:
                return line
            return YamlInterface._find_line_in_node(node[step], rest)

        if isinstance(node, list):
            if step == "[list_item]":
                for idx, item in enumerate(node):
                    child_line = YamlInterface._find_line_in_node(item, rest)
                    if child_line is not None:
                        return child_line
                    if not rest:
                        lc_entry = getattr(node, "lc", None)
                        if lc_entry and hasattr(lc_entry, "data") and idx in lc_entry.data:
                            return lc_entry.data[idx][0] + 1
                return None
            try:
                idx = int(step)
            except (TypeError, ValueError):
                return None
            if 0 <= idx < len(node):
                lc_entry = getattr(node, "lc", None)
                line = None
                if lc_entry and hasattr(lc_entry, "data") and idx in lc_entry.data:
                    line = lc_entry.data[idx][0] + 1
                if not rest:
                    return line
                return YamlInterface._find_line_in_node(node[idx], rest)

        return None

    @classmethod
    def find_line_number(cls, filenames: Iterable[str], key_path: List[str]) -> Tuple[Optional[str], Optional[int]]:
        """Find the file and 1-based line number for a key_path across YAML files (last file wins)."""
        if not filenames or not key_path:
            return None, None

        rt_yaml = yaml.YAML(typ='rt')
        for filename in reversed(list(filenames)):
            if not filename or not os.path.isfile(filename):
                continue
            try:
                with open(filename, encoding='utf8') as f:
                    data = rt_yaml.load(f)
                line = cls._find_line_in_node(data, key_path)
                if line is not None:
                    return filename, line
            except Exception:   # pylint: disable-msg=broad-except
                continue

        return None, None

    def save(self, filename: str, data: dict, use_fsync: bool) -> None:   # pragma: no cover
        """Save config to yaml file."""
        with open(filename, 'w', encoding='utf8') as output_file:
            _get_yaml().dump(data, output_file)

            if use_fsync:
                try:
                    output_file.flush()
                    os.fsync(output_file.fileno())
                except (OSError, TypeError) as e:
                    self.log.error("Disk sync failed for %s - %s", filename, e)
