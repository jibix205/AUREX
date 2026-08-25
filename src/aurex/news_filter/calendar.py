from aurex.news_filter.models import NewsPriority

RANK={NewsPriority.LOW:0,NewsPriority.MEDIUM:1,NewsPriority.HIGH:2,NewsPriority.CRITICAL:3}
def priority_at_least(value,minimum):return RANK[value]>=RANK[minimum]
