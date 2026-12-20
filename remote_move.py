"""Server-side moves; never download/delete or automatically retry a rename."""
import posixpath
from backend import remote_join


def move_items(adapter, source, destination, items, check=lambda:None):
    for p in (source,destination):
        if not p or any(c in p for c in '\r\n\x00'):
            raise ValueError('Invalid remote directory')
    check()
    source, existing=adapter.list(source)
    # Resolve relative paths against the original source, not a previous listing.
    if not destination.startswith('/') and not posixpath.isabs(destination):
        destination=posixpath.join(source,destination)
    destination, targets=adapter.list(destination)
    src_norm=posixpath.normpath(source).casefold()
    dst_norm=posixpath.normpath(destination).casefold()
    if src_norm==dst_norm:raise ValueError('Source and destination are the same folder')
    entries={e.name:e for e in existing}; names={e.name.casefold() for e in targets}; planned=[]
    for item in items:
        check(); name=item.name; a=remote_join(source,name); b=remote_join(destination,name)
        e=entries.get(name)
        if e is None or (e.directory,e.link)!=(item.directory,item.link) or (not e.directory and e.size!=item.size):
            raise ValueError(f'Source changed or is missing: {name}')
        if e.link:raise ValueError(f'Symbolic links are not moved: {name}')
        if name.casefold() in names:raise FileExistsError(f'Destination already contains {name}; nothing overwritten')
        if e.directory and (dst_norm.startswith(posixpath.normpath(a).casefold().rstrip('/')+'/') or dst_norm==posixpath.normpath(a).casefold()):
            raise ValueError(f'Cannot move {name} inside itself')
        names.add(name.casefold());planned.append((a,b,name))
    moved=[]
    for a,b,name in planned:
        try:
            check()
            # Recheck immediately before RNTO. FTP has no atomic no-replace operation.
            _,current=adapter.list(destination)
            if any(e.name.casefold()==name.casefold() for e in current):raise FileExistsError(name)
            adapter.rename(a,b)
            moved.append(name)
        except Exception as exc:
            raise RuntimeError(f'Move stopped after {len(moved)}/{len(planned)} item(s). Check both folders before retrying; the last rename may have succeeded if the connection was lost.\n{exc}') from exc
    return len(moved)
