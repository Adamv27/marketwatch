

def wrap_as_list_or_return_list(data):
    if type(data) == list:
        return data
    return [data]