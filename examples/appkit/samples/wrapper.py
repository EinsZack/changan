from my_filter import brighten


def process_image(image, params):
    return brighten(image, params['amount'])
