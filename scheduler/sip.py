from os import path
from shutil import copyfile, move


from loguru import logger
from scheduler import FileBasedScheduler,Seed
from generator import Tree
from mutator import Mutator


from utils import get_cpim_msg,get_text_msg,default_msg
import json

from constant import GRAMMAR_FILE,MAX_PRIORITY,MAX_TEMPERATURE

GRAMMAR = json.load(open(GRAMMAR_FILE,"r"))


class SipScheduler(FileBasedScheduler):
    def __init__(self, corpus_dir,**kwargs):
        super().__init__(GRAMMAR,corpus_dir,**kwargs)


    def get_next_seed(self,**kwargs) -> Seed:
        while True:
            try:
                seed = super().get_next_seed(**kwargs)
                return seed
            except Exception as e:
                if "No seeds available" == str(e):
                    self.generate_new_seed(amount=10)
                    continue
                else:
                    raise e

            #logger.error(f"Error getting next seed: {e}")
            #raise e
            return None, None


    def feedback_with_resp(self,seed,resp):
        if resp and resp.status_code in [200,201,202,180,183]:
        # call_id is seed id
            #call_id = resp.headers.get(b'Call-ID').decode()
            self.fine_feedback(seed.tree,True,0,MAX_TEMPERATURE)

    def feedback(self,seed,success_count):
        if success_count > 0:
            self.fine_feedback(seed.tree,True,0,MAX_TEMPERATURE)

    @staticmethod
    def get_tested_msg(seed_id:str,receiver:str,sender:str,fake_sender:str,sip_server:str,sip_port:str,body_type) -> tuple[bytes,bytes,bytes]:
        t = SipScheduler.get_tested_seed(seed_id)
        return SipScheduler.from_headers_markup(t,receiver,sender,fake_sender,sip_server,sip_port,body_type=body_type)
