output "job_name" {
  value = aws_glue_job.slinky.name
}

output "job_arn" {
  value = aws_glue_job.slinky.arn
}

output "trigger_name" {
  value = aws_glue_trigger.slinky_schedule.name
}

output "log_groups" {
  value = [for g in aws_cloudwatch_log_group.slinky : g.name]
}
