
class TestInput:
    def __init__(self,method:str,priority:int,headers:dict[str,str],body:str=None,receivers:list[str]=None,type:str=None,fake_sender:str=None,seed:str=None):
        self.seed = seed
        self.method = method
        self.priority = priority
        self.headers = headers
        self.body = body
        self.fake_sender = fake_sender
        self.receivers = receivers
        self.type = type

    def __lt__(self,other:"TestInput") -> bool:
        return self.priority < other.priority

    def __repr__(self):
        return f"TestInput(method={self.method}, uri={self.uri}, headers={self.headers}, body={self.body})"