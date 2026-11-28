import ast
from pathlib import Path


MAIN_PATH = Path(__file__).parents[1] / "app" / "main.py"


def _top_level_nodes():
    tree = ast.parse(MAIN_PATH.read_text(encoding="utf-8"))
    return tree.body


def _get_attribute_chain(func) -> list[str] | None:
    """Recursively collect all names in an attribute chain, e.g. Base.metadata.create_all -> ['Base', 'metadata', 'create_all']"""
    if isinstance(func, ast.Name):
        return [func.id]
    elif isinstance(func, ast.Attribute):
        inner = _get_attribute_chain(func.value)
        if inner is not None:
            return inner + [func.attr]
    return None


def _node_contains_call(node, function_name: str) -> bool:
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        chain = _get_attribute_chain(child.func)
        if chain and chain[-1] == function_name:
            return True
    return False


def test_security_validation_precedes_database_import_and_create_all():
    nodes = _top_level_nodes()

    validation_indices = [
        index
        for index, node in enumerate(nodes)
        if isinstance(node, ast.Expr)
        and _node_contains_call(node, "validate_security_configuration")
    ]
    assert validation_indices, "security validation must execute at module initialization"
    validate_index = min(validation_indices)

    database_import_indices = [
        index
        for index, node in enumerate(nodes)
        if isinstance(node, ast.ImportFrom) and node.module == "app.database"
        and any(alias.name in {"Base", "engine"} for alias in node.names)
    ]
    assert database_import_indices, "main.py must expose the database Base/engine import"
    assert validate_index < min(database_import_indices)

    create_all_indices = [
        index
        for index, node in enumerate(nodes)
        if _node_contains_call(node, "create_all")
    ]
    assert create_all_indices, "main.py must preserve the create_all call"
    assert validate_index < min(create_all_indices)
