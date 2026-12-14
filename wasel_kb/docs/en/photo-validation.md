# Photo check

## How the photo check works

The sender uploads a photo of the item, taken before sealing it, when creating the request. The YOLO object-detection model checks it and gives each detected object a confidence score. There are three outcomes: approved, rejected, or unclear. The 40% and 70% confidence values will be tuned during testing.

## Photo approved

The photo is approved when no prohibited item, person or oversized object is detected with a confidence of 40% or higher, and the size and weight are within the limits. This includes the case where YOLO detects nothing at all, because a normal item that YOLO does not recognize is still a valid package. The sender then sees the price, confirms and pays, and seals the package in opaque packaging.

## Photo rejected

The photo is rejected when a prohibited item, a person or an oversized object is detected with a confidence of 70% or higher. The request is rejected and the user sees the reason.

## Photo unclear and manual review

The photo is unclear when it is too blurry or dark, or when a prohibited item, person or oversized object is detected with a confidence of 40% or higher but below 70%. The website asks the user to take the photo again, up to 3 times. After the third unclear attempt, the admin receives a request to view the photo, and a 10-minute timer appears for the user. If the admin does not answer before the timer ends, the delivery is rejected.

## When the photo is checked

The photo is only checked at upload. The sealed package is checked later by weight at pickup, and by the receiver if the contents do not match the photo.
