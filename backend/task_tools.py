from backend.database import (
    init_db,
    create_task as db_create_task,
    list_tasks as db_list_tasks,
    complete_task as db_complete_task,
    reopen_task as db_reopen_task,
    delete_task as db_delete_task,
)

def list_tasks(include_completed: bool = True) -> dict:
    """List CampusPilot student tasks."""
    init_db()
    tasks = db_list_tasks(include_completed=include_completed)
    return {"success": True, "count": len(tasks), "tasks": tasks}


def create_task(
    title: str,
    description: str = "",
    due_date: str = "",
) -> dict:
    """Create a student task."""
    init_db()
    try:
        task = db_create_task(
            title=title,
            description=description,
            due_date=due_date,
        )
        return {"success": True, "task": task}
    except ValueError as exc:
        return {"success": False, "error": str(exc)}


def complete_task(task_id: int) -> dict:
    """Mark a task as completed."""
    init_db()
    task = db_complete_task(task_id)
    if task is None:
        return {"success": False, "error": f"Task {task_id} was not found."}
    return {"success": True, "task": task}


def reopen_task(task_id: int) -> dict:
    """Reopen a completed task."""
    init_db()
    task = db_reopen_task(task_id)
    if task is None:
        return {"success": False, "error": f"Task {task_id} was not found."}
    return {"success": True, "task": task}


def delete_task(task_id: int) -> dict:
    """Permanently delete a task."""
    init_db()
    deleted = db_delete_task(task_id)
    if not deleted:
        return {"success": False, "error": f"Task {task_id} was not found."}
    return {"success": True, "message": f"Task {task_id} deleted."}


TOOLS = {fn.__name__: fn for fn in (list_tasks, create_task, complete_task, reopen_task, delete_task)}
