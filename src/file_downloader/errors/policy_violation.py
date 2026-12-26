class PolicyViolationError(Exception):
    """
    A remote file or one of its sources breaks the download policy.

    The host may not be allowed, a required digest may be missing, or the file may exceed the size limit.
    """
