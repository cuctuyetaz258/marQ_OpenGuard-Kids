"""Run TV2 only while the disclosed TV1 tray is present."""
from filters.dns_proxy import DNSProxy
from filters.app_control import AppController

class FilterRuntime:
    def __init__(self, agent, port, username, dry_run=True):
        self.agent=agent
        self.port=port
        self.username=username
        self.dry_run=dry_run
        self.dns=None
        self.apps=None
        self.current=None

    def update(self):
        if not self.agent.visible():
            self.close()
            return
        policy=self.agent.filter_policy()
        signature=policy.to_dict()
        if self.dns is None:
            callbacks=dict(notice_sink=self.agent.filter_notice,event_sink=self.agent.filter_event,
                           device_id=self.agent.config["device_id"],child_id=self.agent.config["child_id"])
            self.dns=DNSProxy(policy,port=self.port,also_ipv6_loopback=self.port==53,**callbacks)
            try:
                self.dns.start()
                if self.username:
                    self.apps=AppController(policy,username=self.username,dry_run=self.dry_run,**callbacks)
                    self.apps.start()
            except Exception:
                self.close()
                raise
        elif signature!=self.current:
            self.dns.update_policy(policy)
            if self.apps: self.apps.update_policy(policy)
        self.current=signature

    def close(self):
        if self.apps:
            self.apps.stop()
            self.apps=None
        if self.dns:
            self.dns.stop()
            self.dns=None
        self.current=None
