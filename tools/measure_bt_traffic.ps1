# Read only. Run from the repository root. Times refer to the end of each sample.
New-Item -ItemType Directory -Force -Path outputs | Out-Null
$ErrorActionPreference='Stop'
$token=gcloud auth print-access-token
$base='https://monitoring.googleapis.com/v3/projects/portfolio-8227c'
$headers=@{Authorization="Bearer $token"}
$end=[DateTime]::UtcNow
$start=$end.AddHours(-2)
function Read-MetricSeries($metric) {
 $next=''
 $filter=[uri]::EscapeDataString('metric.type="'+$metric+'"')
 $uri="$base/timeSeries?filter=$filter&interval.startTime=$($start.ToString('s'))Z&interval.endTime=$($end.ToString('s'))Z"
 do {
  $page=Invoke-RestMethod -Headers $headers -Uri ($uri+$next)
  $page.timeSeries
  $next=if($page.nextPageToken){"&pageToken="+$page.nextPageToken}
 } while($next)
}
$rows=foreach ($metric in 'sent_bytes_count','sent_payload_bytes_count','active_connections','request_count') {
 $path=if ($metric -eq 'request_count') {'run.googleapis.com/request_count'} else {"firebasedatabase.googleapis.com/network/$metric"}
 foreach ($series in (Read-MetricSeries $path)) {
  if (!$series) {continue}
  $name=$series.resource.labels.table_name
  if ($metric -eq 'request_count') {
   $name=$series.resource.labels.service_name
   if ($name -notin 'btgetairalerts','getairalerts','btgetpowerschedules','btrefreshairalerts') {continue}
  } elseif ($name -ne 'portfolio-8227c-default-rtdb') {continue}
  foreach ($pt in $series.points) {
   [pscustomobject]@{utc=([datetimeoffset]$pt.interval.endTime).UtcDateTime.ToString('s')+'Z';metric=$metric;service=$name;code=$series.metric.labels.response_code;value=[int64]$pt.value.int64Value}
  }
 }
}
$file="outputs/bt-traffic-$($end.ToString('yyyyMMdd-HHmmss')).csv"
$rows | Sort-Object utc,metric,service | Export-Csv $file -NoTypeInformation -Encoding utf8
$file
$rows | Group-Object metric,service | ForEach-Object { "$($_.Name) $($_.Count) $($_.Group[0].utc) $($_.Group[0].value)" }
