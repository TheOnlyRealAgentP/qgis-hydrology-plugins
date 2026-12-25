def run(iface, processing, root, out, say, grab):
    """Builds the posters named in POSTER (all of them without it) as small pictures."""
    from maps import posters, retro
    iface.mainWindow().resize(1200, 800); posters.make(say, out)
