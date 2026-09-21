<?php
// Repack edited PHP without Composer/Box downloads or executing vendor code.
// php -d phar.readonly=0 repack-phar.php ORIGINAL.phar EDITED_DIRECTORY OUTPUT.phar
if ($argc !== 4 || file_exists($argv[3]) || !is_dir($argv[2])) {
    fwrite(STDERR, "Usage: repack-phar.php original.phar edited-directory NEW-output.phar\n");
    exit(2);
}
$original = new Phar($argv[1]);
$output = new Phar($argv[3]);
$output->startBuffering();
$output->buildFromDirectory(realpath($argv[2]));
$output->setStub($original->getStub());
$output->setSignatureAlgorithm(Phar::SHA256);
$output->stopBuffering();
chmod($argv[3], 0755);
echo "Repacked editable PHP with SHA256 signature (not byte-identical to upstream).\n";
