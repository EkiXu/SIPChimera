import os
import time
from queue import PriorityQueue
import hashlib

from loguru import logger

import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from generator import Tree, get_tree_id
from mutator import Mutator
from constant import INITIAL_TEMPATURE, INITIAL_PRIORITY,MAX_PRIORITY,MAX_TEMPERATURE

class Seed:
    def __init__(self,seed_id:str=None,tree:Tree=None,temperature:int=0,priority:int=0):
        self.seed_id = seed_id
        self.tree = tree
        self.temperature = temperature
        self.priority = priority

    def load_seed(self,seed_data:str):
        self.tree = Tree(serialized_data=seed_data)
        self.seed_id = hashlib.md5(seed_data.encode()).hexdigest()

    def load_seed_from_file(self,seed_path:str):
        with open(seed_path,"r") as f:
            data = f.read()
            self.tree= Tree(serialized_data=data)
        self.seed_id = os.path.basename(seed_path)[:-6]
        self.temperature = 0
        self.priority = 0
    
    def __lt__(self,other):
        return self.priority < other.priority

class FileBasedScheduler:
    def __init__(self, gammar,corpus_dir: str,**kwargs):
        """
        Initialize the Corpus Manager.

        :param directory: Path to the directory to monitor for seed files.
        """
        self.queue_dir = os.path.join(corpus_dir,"queue")
        self.tested_dir = os.path.join(corpus_dir,"tested")
        self.solution_dir = os.path.join(corpus_dir,"solution")
        self.grammar = gammar
        self.seed_queue = PriorityQueue()


        if kwargs.get("must_have_token_list",None) is not None:
            self.must_have_token_list = kwargs.get("must_have_token_list")
        else:
            self.must_have_token_list = []

        if kwargs.get("frozen_symbol",None) is not None:
            self.frozen_symbol = kwargs.get("frozen_symbol")
        else:
            self.frozen_symbol = []

        #self.delete_set = set()

        # Ensure the directory exists
        os.makedirs(self.queue_dir, exist_ok=True)
        os.makedirs(self.tested_dir, exist_ok=True)
        os.makedirs(self.solution_dir, exist_ok=True)

        self._load_existing_seeds()

        # cleanup_threading = threading.Thread(target=self.tested_dir_cleanup_thread)
        # cleanup_threading.start()

        #self._start_watching()

    def _load_existing_seeds(self):
        """
        Load existing seeds from the directory into the seed queue.
        """
        for filename in os.listdir(self.queue_dir):
            file_path = os.path.join(self.queue_dir, filename)
            if os.path.isfile(file_path):
                seed = Seed()
                seed.load_seed_from_file(file_path)
                self.seed_queue.put(seed)
        logger.info(f"Loaded {self.seed_queue.qsize()} seeds from {self.queue_dir}")

    def add_tree(self, tree: Tree,priority:int=0,temperature:int=0):
        seed_data = tree.serialize()

        md5helper = hashlib.md5()
        md5helper.update(seed_data.encode())
        seed_id = md5helper.hexdigest()

        seed_path = os.path.join(self.queue_dir, f"{seed_id}.input")

        with open(seed_path, "w") as f:
            f.write(seed_data)

        seed = Seed()
        seed.load_seed(seed_data)
        seed.priority = priority
        seed.temperature = temperature
        seed.seed_id = seed_id

        self.seed_queue.put(seed)

        return seed

    def add_seed(self, seed: Seed):
        """
        Add a seed to the directory and queue.

        :param seed: Seed to add.
        """
        md5helper = hashlib.md5()
        seed_data = seed.tree.serialize()
        md5helper.update(seed_data.encode())
        seed_id = md5helper.hexdigest()
        seed_path = os.path.join(self.queue_dir, f"{seed_id}.input")
        with open(seed_path, "w") as f:
            f.write(seed_data)

        seed.seed_id = seed_id
        self.seed_queue.put(seed)
        
        # will be handled by the observer
        #self.seed_queue.put(seed_path)
        return seed_id

    def delete_seed(self, seed_id: str):
        """
        Remove a seed from the directory and queue.

        :param seed_id: Name of the seed file to remove.
        """

        seed_name = f"{seed_id}.input"
        seed_path = os.path.join(self.queue_dir, seed_name)
        if not os.path.exists(seed_path):
            seed_path = os.path.join(self.tested_dir, seed_name)

        if os.path.exists(seed_path):
            os.remove(seed_path)
            #logger.info(f"Seed {seed_path} deleted")
        else:
            pass
            #logger.info(f"Seed not found: {seed_path}")

    def just_get_seed(self,**kwargs) -> Seed:
        """
        Get the next seed from the queue.
        """
        if self.seed_queue.empty():
            raise Exception("No seeds available")
        return self.seed_queue.get()

    def get_next_seed(self,**kwargs) -> Seed:
        """
        Get the next seed from the queue.

        :return: Path to the next seed file.
        """
        while True:
            if self.seed_queue.empty():
                #self.generate_new_seed(amount=10)
                raise Exception("No seeds available")

            seed_element:Seed = self.seed_queue.get()

            # if the seed is interesting, we will add it back to the queue and let it mutate again while cooling down
            if seed_element.temperature > 0:
                seed_element.temperature -= 1
                seed_element.priority = min(seed_element.priority + 1,MAX_PRIORITY)
                self.seed_queue.put(seed_element)

            if seed_element.temperature == 0:
                self.delete_seed(seed_element.seed_id)

            tree = seed_element.tree

            weight_table = kwargs.get("weight_table",None)

            
            MAX_NODES = 1000
            MAX_TEMPERATURE = 10

            # more nodes, more likely to shrink, less likely to grow
            # less temperature, more likely to shrink, more likely to grow

            shrink_weight = max(len(tree.node_pool) / MAX_NODES,1) 
            keep_weight = (1 - shrink_weight) * (seed_element.temperature / MAX_TEMPERATURE)
            grow_weight = 1 - shrink_weight - keep_weight
            
            if weight_table is None:
                weight_table = {
                    'remove_random_character': shrink_weight ,
                    'insert_random_character': grow_weight,
                    'replace_random_character': keep_weight,
                    'encode_characters': keep_weight,
                    'remove_random_node': shrink_weight,
                    'replace_random_node': keep_weight,
                    'duplicate_random_node': shrink_weight,
                }

            mutator = Mutator(tree,str(time.time()),weight_table=weight_table,frozen_symbol=self.frozen_symbol)

            #assert "__FAKESENDER__" in self.frozen_symbol
            #mutator = Mutator(tree,str(time.time()),frozen_symbol=self.frozen_symbol)
            mutator.mutate_input()
            seed_id = get_tree_id(tree)


            NO_MUST_HAVE_TOKEN = False

            if self.must_have_token_list is not None:
                for token in self.must_have_token_list:
                    if not tree.exist_token(token):
                        #logger.debug(f"tree: {tree.dump()}")
                        #logger.debug(f"tree: {tree.node_count_pool}")
                        NO_MUST_HAVE_TOKEN = True
                        break
                if NO_MUST_HAVE_TOKEN:
                    continue
            #logger.debug(f"tree: {tree.node_count_pool}")

            # new seed after mutated, but succeed with the same temperature and priority as the original seed
            return Seed(seed_id=seed_id,tree=tree,temperature=seed_element.temperature,priority=seed_element.priority)
    

    def generate_new_seed(self,init_state="<START>",amount=10) -> tuple[str,Tree]:
        """
        Generate a new seed.

        :return: Path to the new seed file.
        """
        t = Tree(self.grammar)
        for _ in range(amount):
            t.generate(init_state=init_state)
            logger.debug(t.dump())
            seed = Seed(tree=t,temperature=INITIAL_TEMPATURE,priority=INITIAL_PRIORITY)
            seed_id = self.add_seed(seed)

        return seed


    def tested_dir_cleanup_thread(self):
        folder_path = self.tested_dir
        age_threshold = 1 * 60
        current_time = time.time()  # Get the current time in seconds since epoch

        # Iterate over all files in the specified folder
        # Run the function every 30 minutes
        while True:
            for filename in os.listdir(folder_path):
                file_path = os.path.join(folder_path, filename)

                # Skip directories
                if os.path.isdir(file_path):
                    continue
                # Get the last modification time of the file
                file_age = current_time - os.path.getmtime(file_path)

                # If the file is older than the threshold, remove it
                if file_age > age_threshold:
                    try:
                        os.remove(file_path)
                        logger.info(f"Removed: {file_path}")
                    except Exception as e:
                        logger.info(f"Error removing {file_path}: {e}")
            time.sleep(age_threshold)

    def add_solution(self,seed:Seed):
        seed_data = seed.tree.serialize()
        md5helper = hashlib.md5()
        seed_id = hashlib.md5().hexdigest()
        seed_path = os.path.join(self.solution_dir, f"{seed_id}.input")
        with open(seed_path, "w") as f:
            f.write(seed_data)
        return seed_id

    def fine_feedback(self,tree:Tree,success:bool,priority:int,temperature:int):
        seed = Seed(tree=tree,priority=priority,temperature=temperature)
        if success:
            self.add_solution(seed)
        self.add_seed(seed)

    def seed_feedback(self,seed:Seed,success:bool):
        if success:
            self.add_solution(seed)
        logger.debug(f"Adding seed: {seed.seed_id} priority: {seed.priority} temperature: {seed.temperature}")
        self.add_seed(seed)

# Example Usage:
if __name__ == "__main__":
    import random


    GRAMMAR = open("./grammar/auth_headers.json").read()

    manager = FileBasedScheduler(GRAMMAR,corpus_dir="./corpus")

    init = True

    if init == True:
        from generator import Tree
        seed = Tree(GRAMMAR)
        for i in range(10):
            seed.generate()
            manager.add_seed(seed)


    try:
        #print("Watching directory for changes. Press Ctrl+C to exit.")
        while True:
            seed_id,next_seed = manager.get_next_seed()
            if next_seed:
                print(f"Processing seed: {next_seed.dump()}")
            else:
                print("No seeds to process. Waiting for new seeds...")
            random_success = random.random() < 0.5
            random_interesting = random.random() < 0.5
            manager.feedback(next_seed,random_success,random_interesting)
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("Stopping manager.")
        manager.stop()
