from aurex.learning.models import ModelMetadata,ModelVersion,TrainingConfiguration
class LearningRegistry:
 def __init__(self):self.models={};self.configurations={}
 def register_model(self,metadata:ModelMetadata):
  key=f'{metadata.version.model_id}:{metadata.version.version}'
  if key in self.models:raise ValueError('Duplicate model version.')
  self.models[key]=metadata
 def register_training(self,configuration:TrainingConfiguration):
  if configuration.configuration_id in self.configurations:raise ValueError('Duplicate training configuration.')
  self.configurations[configuration.configuration_id]=configuration
