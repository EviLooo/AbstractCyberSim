$ErrorActionPreference = 'Stop'
$model = 'gemini-3.8-flash'
$key = $env:GEMINI_API_KEY
if ([string]::IsNullOrWhiteSpace($key)) {
    $secret = Read-Host 'Paste your Google AI Studio API key' -AsSecureString
    $key = [System.Net.NetworkCredential]::new('', $secret).Password
}
if ([string]::IsNullOrWhiteSpace($key)) {
    throw 'An API key is required.'
}

$body = @{
    contents = @(@{ parts = @(@{
        text = 'Classify this item: banana. Return the item and its category, using lowercase.'
    }) })
    generationConfig = @{
        maxOutputTokens = 1024
        responseMimeType = 'application/json'
        responseJsonSchema = @{
            type = 'object'
            properties = @{
                item = @{ type = 'string' }
                category = @{ type = 'string'; enum = @('fruit', 'vegetable') }
            }
            required = @('item', 'category')
        }
    }
} | ConvertTo-Json -Depth 10

try {
    $response = Invoke-RestMethod -Method Post -TimeoutSec 60 `
        -Uri "https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent" `
        -Headers @{ 'x-goog-api-key' = $key } -ContentType 'application/json' -Body $body
} catch {
    if ($_.Exception.Response) {
        throw "Gemini API request failed with HTTP $([int]$_.Exception.Response.StatusCode)."
    }
    throw 'Gemini API request failed before an HTTP response. Check connectivity.'
} finally {
    Remove-Variable key
}

$candidate = $response.candidates | Select-Object -First 1
$answer = ($candidate.content.parts | Where-Object { -not $_.thought } | ForEach-Object { $_.text }) -join ''
if ($candidate.finishReason -ne 'STOP' -or [string]::IsNullOrWhiteSpace($answer)) {
    throw "No complete final answer. Finish reason: $($candidate.finishReason)"
}
$result = ConvertFrom-Json -InputObject $answer
if ($result.item -cne 'banana' -or $result.category -cne 'fruit') {
    throw 'Gemini returned JSON, but the expected classification did not match.'
}
Write-Output "$model passed: $answer"
