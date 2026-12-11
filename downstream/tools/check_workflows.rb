# SPDX-License-Identifier: Apache-2.0
# A narrow fail-closed structural check for this fork's workflow policy.
# Ruby's standard YAML parser is used only by CI; the report runtime stays Python-only.
require 'yaml'
require 'date'
require 'digest'

root = ARGV.fetch(0, File.expand_path('../..', __dir__))
dir = File.join(root, '.github', 'workflows')
upstream = %w[build.yml codeql-analysis.yml hygiene.yml publish.yml release.yml]
downstream = %w[downstream-ci.yml upstream-watch.yml]
reviewed = {
  'downstream-ci.yml' => 'f74325e33df548383c3c22863203cb12514ff21a8f8f80038a4e7304b13ab2c6',
  'upstream-watch.yml' => '44c4201d7e7961bc1d3b53a10ac904e2c7fb3d038385b154ecdcc2d7a6306eb4',
}
expected = (upstream + downstream).sort
files = Dir.glob(File.join(dir, '*.{yml,yaml}')).map { |f| File.basename(f) }.sort
abort "Unexpected workflow set: #{files.inspect}" unless files == expected

def require_policy(condition, message)
  abort message unless condition
end

def pinned_action?(ref)
  ref.is_a?(String) && ref.match?(/\A[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(?:\/[A-Za-z0-9_.-]+)*@[0-9a-f]{40}\z/)
end

files.each do |name|
  raw = File.binread(File.join(dir, name))
  if reviewed.key?(name)
    require_policy(Digest::SHA256.hexdigest(raw) == reviewed.fetch(name), "#{name}: differs from reviewed workflow contract")
  end
  doc = YAML.safe_load(raw, aliases: false)
  require_policy(doc.is_a?(Hash), "#{name}: invalid workflow")
  events = doc.fetch('on') { doc.fetch(true) } # YAML 1.1 parsers may read on as true.
  require_policy(events.is_a?(Hash), "#{name}: expected explicit event map")
  require_policy((events.keys & %w[pull_request_target workflow_run]).empty?, "#{name}: privileged trigger forbidden")
  jobs = doc.fetch('jobs')
  require_policy(jobs.is_a?(Hash) && !jobs.empty?, "#{name}: no jobs")
  own = downstream.include?(name)
  if own
    require_policy(doc['permissions'] == { 'contents' => 'read' }, "#{name}: expected read-only permissions")
    allowed = name == "upstream-watch.yml" ? %w[schedule workflow_dispatch] : %w[pull_request push schedule workflow_dispatch]
    require_policy(events.keys.sort == allowed, "#{name}: unexpected events")
  end
  jobs.each do |id, job|
    required_guard = own ? "github.repository == 'git-ksk/aws-auto-inventory'" : "github.repository == 'aws-samples/aws-auto-inventory'"
    require_policy(job['if'] == required_guard, "#{name}/#{id}: missing exact repository guard")
    require_policy(!job.key?('uses'), "#{name}/#{id}: reusable workflows require explicit review")
    require_policy(!own || !job.key?('permissions'), "#{name}/#{id}: job permission override forbidden")
    require_policy(!own || !job.key?('environment'), "#{name}/#{id}: environment forbidden")
    steps = job.fetch('steps')
    require_policy(steps.is_a?(Array), "#{name}/#{id}: invalid steps")
    steps.each do |step|
      if step.key?('uses')
        require_policy(pinned_action?(step['uses']), "#{name}/#{id}: action not pinned to full SHA")
        if own
          require_policy(step['uses'].start_with?('actions/checkout@'), "#{name}/#{id}: unreviewed downstream action")
          require_policy(step.fetch('with', {})['persist-credentials'] == false, "#{name}/#{id}: checkout credentials must not persist")
        end
      end
      require_policy(!own || !step.to_s.include?('secrets.'), "#{name}/#{id}: downstream CI must not reference secrets")
    end
  end
end
puts 'Workflow isolation policy: PASS (7 workflows; inherited jobs guarded; actions SHA-pinned; downstream read-only)'
