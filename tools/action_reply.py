"""Recognize only complete rejections from the offline action adapter."""


def definitive_rejection(result):
    # Match the action adapter's complete reply. An outcome alone cannot
    # establish that a lost write is safe to submit again.
    if result.outcome == 'not_found':
        return result.reason == 'item_not_found' and result.retry_after is None
    if result.outcome != 'failed':
        return False
    if result.reason == 'rate_limit':
        return type(result.retry_after) is int and 1 <= result.retry_after <= 3600
    return (result.retry_after is None and result.reason in
            ('rejected', 'reauthenticate', 'forbidden', 'unavailable', 'account_limit'))
