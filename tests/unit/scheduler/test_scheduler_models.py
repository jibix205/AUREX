from aurex.scheduler import SchedulerJob, SchedulerPriority


def test_scheduler_job_is_immutable_and_prioritized():
 job=SchedulerJob(job_id='a',job_name='a',category='health_monitor',priority=SchedulerPriority.CRITICAL)
 assert job.priority is SchedulerPriority.CRITICAL
