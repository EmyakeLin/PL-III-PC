from models.observations import observable


@observable
class GameRule():
    MAX_CHAR_COUNT: int
    DRAW_COUNT: int
    PLACE_CAPACITY: int
    MAX_BASIC_COST: int
    CHAR_INDEPENDENT_COST: int

    def __init__(self):

        # rule
        self.MAX_CHAR_COUNT = 3

        self.DRAW_COUNT = 2

        self.PLACE_CAPACITY = 2

        self.MAX_BASIC_COST = 5
        self.CHAR_INDEPENDENT_COST = 1
