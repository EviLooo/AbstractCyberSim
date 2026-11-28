param([string]$Model = 'gpt-4.1-mini')

$ErrorActionPreference = 'Stop'
$key = $env:OPENAI_API_KEY
if ([string]::IsNullOrWhiteSpace($key)) {
    $secret = Read-Host 'Paste your OpenAI API key' -AsSecureString
    $key = [System.Net.NetworkCredential]::new('', $secret).Password
    $secret.Dispose()
}
if ([string]::IsNullOrWhiteSpace($key)) {
    throw 'An OpenAI API key is required.'
}

$body = @{
    model = $Model
    input = 'Classify banana. Return the lowercase item and its category.'
    store = $false
    max_output_tokens = 512
    text = @{ format = @{
        type = 'json_schema'
        name = 'classification'
        strict = $true
        schema = @{
            type = 'object'
            properties = @{
                item = @{ type = 'string' }
                category = @{ type = 'string'; enum = @('fruit', 'vegetable') }
            }
            required = @('item', 'category')
            additionalProperties = $false
        }
    } }
} | ConvertTo-Json -Depth 12

try {
    $response = Invoke-RestMethod -Method Post -TimeoutSec 60 -Uri 'https://api.openai.com/v1/responses' `
        -Headers @{ Authorization = "Bearer $key" } -ContentType 'application/json' -Body $body
} catch {
    if ($_.Exception.Response) {
        throw "OpenAI API request failed with HTTP $([int]$_.Exception.Response.StatusCode)."
    }
    throw 'OpenAI API request failed before an HTTP response.'
} finally {
    Remove-Variable key
}

if ($response.status -ne 'completed') {
    throw "OpenAI response status: $($response.status). Reason: $($response.incomplete_details.reason)"
}
$parts = $response.output | Where-Object { $_.type -eq 'message' } | ForEach-Object { $_.content }
if ($parts | Where-Object { $_.type -eq 'refusal' }) {
    throw 'OpenAI returned a refusal.'
}
$answer = ($parts | Where-Object { $_.type -eq 'output_text' } | ForEach-Object { $_.text }) -join ''
$result = ConvertFrom-Json -InputObject $answer
if ($result.item -cne 'banana' -or $result.category -cne 'fruit') {
    throw 'OpenAI returned JSON, but the expected classification did not match.'
}
Write-Output "$Model passed: $answer"
