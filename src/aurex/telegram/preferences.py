from aurex.notifications import NotificationConfiguration


class NotificationPreferenceEditor:
 def __init__(self,configuration):self.configuration=configuration
 def update(self,changes):self.configuration=NotificationConfiguration.model_validate({**self.configuration.model_dump(mode='json'),**changes});return self.configuration
