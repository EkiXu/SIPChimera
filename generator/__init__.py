from .model import Tree
from hashlib import md5


def get_tree_id(tree: Tree) -> str:
    """
    Get the unique ID of a tree.
    
    :param tree: Tree to get the ID of.
    :return: ID of the tree.
    """
    data = tree.serialize()
    return md5(data.encode()).hexdigest()