class RuntimeMetrics:
 def __init__(self,registry=None):self.registry=registry;self.values={}
 def increment(self,name,value=1):self.values[name]=self.values.get(name,0)+value;self.registry and self.registry.increment(name,value)
 def timing(self,name,value):self.values[name]=value;self.registry and self.registry.gauge(name,value)
