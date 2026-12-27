def cost(product):
    return product.price * product.count


def prepare(data):
    return data


def save(tag, body):
    return tag, body


def assemble(stock, keys, confirmed):
    names = {item.code: item.title for item in stock}
    block = {'rows': {k: names[k] for k in keys}}
    content = prepare(block)
    receipt = save('sale', content)
    return receipt
