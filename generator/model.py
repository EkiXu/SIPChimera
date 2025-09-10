import json
from .utils import encode
from .config import CHARSET_POOL
import re
import traceback

import random
from collections import deque
import copy

class Node:
    val:str
    is_terminal:bool
    fa: "Node"
    children:list["Node"]
    delete_mark:bool
    def __init__(self,fa:"Node"=None,val:str=None):
        self.fa = fa
        self.val = val
        self.is_terminal = False
        self.children = None
        self.delete_mark = False
        self.is_visited = False
        
        pass
    def expand(self,grammar:dict[str,list[str,list[str]]]) -> list["Node"]:
        rule:str = None
        try:
            if self.val in grammar.keys():
                rule = self.val
        except Exception as e:
            print("[debug] %s" % self.val)
            traceback.print_exc()
            raise e
            

        if rule == None:
            self.is_terminal = True
            return []

        if isinstance(grammar[rule][0],tuple):
            possible_rule = [child_rule for child_rule,_ in grammar[rule]]
            weight = [weight for _,weight in grammar[rule]]
            choice_rule = random.choices(possible_rule,weights=weight,k=1)[0]
        elif isinstance(grammar[rule][0],list) and len(grammar[rule][0]) == 2  and (isinstance(grammar[rule][0][1],int) or isinstance(grammar[rule][0][1],float)):
            possible_rule = [weight_rule[0] for weight_rule in grammar[rule]]
            weight = [weight_rule[1] for weight_rule in grammar[rule]]
            choice_rule = random.choices(possible_rule,weights=weight,k=1)[0]
        elif isinstance(grammar[rule][0],dict):
            possible_rule = [child_rule['rule'] for child_rule in grammar[rule]]
            weight = [child_rule['weight'] for child_rule in grammar[rule]]
            choice_rule = random.choices(possible_rule,weights=weight,k=1)[0]
        else:
            choice_rule = random.choice(grammar[rule])
        children:list[Node] = []
        for node_type in choice_rule:
            real_node_type = node_type
            children.append(Node(self,real_node_type))
        self.children = children
        return children
    def delete(self):
        #print("[debug] deleting node %s" % self.val)
        self.delete_mark = True
    def recover(self):
        #print("[debug] recovering node %s" % self.val)
        self.delete_mark = False

    def __repr__(self) -> str:
        return json.dumps(self,cls=TreeEncoder)

    def __deepcopy__(self, memo):
        """
        Custom deepcopy method, correctly handling circular references
        """
        import copy
        
        if id(self) in memo:
            return memo[id(self)]
        
        new_node = Node()
        memo[id(self)] = new_node
        
        new_node.val = copy.deepcopy(self.val, memo)
        new_node.is_terminal = self.is_terminal
        new_node.delete_mark = self.delete_mark
        new_node.is_visited = self.is_visited
        
        if self.children is not None:
            new_node.children = []
            for child in self.children:
                new_child = copy.deepcopy(child, memo)
                new_child.fa = new_node
                new_node.children.append(new_child)
        else:
            new_node.children = None
            
        new_node.fa = None
        
        return new_node

class TreeEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o,Node):
            if isinstance(o.val,bytes):
                o.val = o.val.decode()
            return {
                "val":o.val,
                "is_terminal": o.is_terminal,
                "delete_mark": o.delete_mark,
                "is_visited": o.is_visited,
                "children": o.children
            }
        if isinstance(o,Tree):
            return {
                "chosen_charset": o.chosen_charset,
                "root": o.root
            }
        else:
            return super().default(o)


class Tree:
    root:Node
    node_pool:list[Node]
    node_count_pool:dict[str,int]
    raw_data: bytes
    chosen_charset: str
    # nbnf
    grammar:dict[str,list[dict[str,list[str]|float]]]
    update_flag:bool

    def __init__(self,gammar:dict[str,list[dict[str,list[str]|float]]]=None,serialized_data:str=None):
        self.grammar = gammar
        self.update_flag = True
        if serialized_data != None:
            self.unserialize(serialized_data)

    def generate(self,init_state:str="<START>") -> bytes:
        self.root = Node(None,init_state)
        self.node_pool = []
        self.node_count_pool = {}
        self.chosen_charset = random.choice(CHARSET_POOL)
        q = deque()
        q.appendleft(self.root)
        res:bytes = b""
        while q:
            cur:Node = q.popleft()
            self.node_pool.append(cur)
            if cur.val not in self.node_count_pool:
                self.node_count_pool[cur.val] = 0
            self.node_count_pool[cur.val] += 1
            
            children = cur.expand(grammar=self.grammar)
            if cur.is_terminal:
                if isinstance(cur.val,bytes):
                    res += cur.val
                elif isinstance(cur.val,str):
                    res += cur.val.encode()
                continue
            children.reverse()
            q.extendleft(children)
        return res
    
    def exist_token(self,token:str) -> bool:
        if not self.update_flag:
            return token in self.node_count_pool and self.node_count_pool[token] > 0

        self.node_count_pool = {}
        cur = self.root
        q = deque()
        q.appendleft(cur)
        while q:
            cur:Node = q.popleft()
            if cur.val not in self.node_count_pool:
                self.node_count_pool[cur.val] = 0
            self.node_count_pool[cur.val] += 1
            if cur.children is not None:
                q.extendleft(cur.children)

        self.update_flag = False
        
        return token in self.node_count_pool and self.node_count_pool[token] > 0

    def dump(self)->bytes:
        q = deque()
        q.appendleft(self.root)
        res:bytes = b""
        while q:
            cur:Node = q.popleft()
            if cur.delete_mark:
                continue
            children = cur.children
            if cur.is_terminal:
                if isinstance(cur.val,str):
                    cur.val = cur.val.encode()
                res += cur.val
                continue
            if children is None:
                cur.delete_mark = True
                continue
            q.extendleft(children)
        return res


   
    def random_remove_node(self,seed=None,verbose=False)->Node:
        if len(self.node_pool) == 0:
            return None
        if verbose:
            print("[debug] pool amount %d" % len(self.node_pool))
        if seed != None:
            random.seed(seed)
        target = random.randrange(0,len(self.node_pool))
        while self.node_pool[target].delete_mark == True:
            self.node_pool.pop(target)
            if len(self.node_pool) == 0:
                return None
            target = random.randrange(0,len(self.node_pool))

        if verbose:
            print("[debug] deleteing node %s" % self.node_pool[target].val)

        target_node = self.node_pool[target]
        target_node.delete()
        self.node_pool.pop(target)
        self.update_flag = True
        return target_node

    
    def remove_node_children(self,node:Node)->None:
        from collections import deque
        q = deque()
        q.appendleft(node)
        res:str = ""
        while q:
            cur:Node = q.popleft()
            cur.delete()
            if cur.is_terminal:
                continue
            if cur.children is None:
                continue
            q.extendleft(cur.children)
        self.update_flag = True
        return res
    def recover_node(self,node:Node)->bool:
        node.delete_mark = False
        self.node_pool.append(node)
        self.update_flag = True
        return True

    def undict(self,dict_data:dict) -> Node:
        cur = Node()
        for key in dict_data.keys():
            if key == "children":
                if dict_data[key] != None and len(dict_data[key]) > 0:
                    cur.children = []
                    for child_data in dict_data[key]:
                        child_node = self.undict(child_data)
                        child_node.fa = cur
                        cur.children.append(child_node)
                        self.node_pool.append(child_node)
            else:
                setattr(cur,key,dict_data[key])
        if cur.val is not None:
            if cur.val not in self.node_count_pool:
                self.node_count_pool[cur.val] = 0
            self.node_count_pool[cur.val] += 1
        return cur


    def serialize(self) -> str:
        return json.dumps(self,cls=TreeEncoder)

    def unserialize(self,raw:str):
        data:dict = json.loads(raw)
        self.node_pool = []
        self.node_count_pool = {}
        self.chosen_charset = data["chosen_charset"]
        self.root = self.undict(data["root"])